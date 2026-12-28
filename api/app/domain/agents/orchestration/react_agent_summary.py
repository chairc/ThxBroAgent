#!/usr/bin/env python
# -*- coding: utf-8 -*-
# Copyright 2026 ThxBro Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""ReAct 执行 Agent 的汇总与最终交付。

负责 summarize 提示词构建、有界等待与心跳调用、JSON 载荷恢复与交付校验、
最终语言纠偏以及末步结果晋升复用。
"""
import asyncio
import logging
from typing import Any, AsyncGenerator, Awaitable, Callable, Dict, Optional

from app.core.features import is_reply_language_enabled, is_reply_language_guard_enabled
from app.core.metrics.agent import AGENT_REPLY_LANGUAGE
from app.domain.agents.language import (
    AUTO_LANGUAGE,
    check_reply_language,
    pick_localized,
    status_text,
    with_language_block,
)
from app.domain.agents.delivery.deliverable_validator import evaluate_final_message
from app.domain.agents.delivery.delivery_json_sanitizer import (
    recover_message_payload,
    sanitize_delivery_json,
)
from app.domain.agents.orchestration.react_agent_constants import (
    _GUARD_REWRITE_INSTRUCTION,
    _GUARD_TIMEOUT_SECONDS,
    _SUMMARIZE_HEARTBEAT_SECONDS,
    _SUMMARIZE_LLM_TIMEOUT_SECONDS,
)
from app.domain.files.models.file import File
from app.domain.sessions.models.event import BaseEvent, ErrorEvent
from app.domain.sessions.models.message import Message

logger = logging.getLogger(__name__)


class ReActSummaryMixin:
    """ReAct 汇总与最终交付职责"""

    def _build_summarize_query(self, files_text: str, language: Optional[str]) -> str:
        """构建汇总 query 并切换提示词包

        Args:
            files_text: 交付文件列表文本
            language: 工作语言

        Returns:
            带语言块的汇总 query
        """
        enabled = is_reply_language_enabled()
        pack = self._apply_prompt_pack(language if enabled else None)
        query = pack.summarize.format(files=files_text)
        return with_language_block(query, language if enabled else None)

    def _record_reply_language(self, language: str, result: str) -> None:
        """记录最终交付语言判定结果（指标异常不阻断交付）"""
        try:
            AGENT_REPLY_LANGUAGE.labels(language=language, result=result).inc()
        except Exception:
            pass

    async def _guard_final_text(self, text: str, language: Optional[str]) -> str:
        """最终交付语言纠偏（缺省关闭，开启且不符时最多重写一次）

        Args:
            text: 最终交付正文
            language: 工作语言

        Returns:
            原文或重写后的正文；重写失败一律保留原文
        """
        if not language or language == AUTO_LANGUAGE:
            return text
        if check_reply_language(language, text):
            if is_reply_language_guard_enabled():
                self._record_reply_language(language, "match")
            return text
        self._record_reply_language(language, "mismatch")
        if not is_reply_language_guard_enabled():
            logger.warning(f"Final delivery language does not match working language ({language}); correction switch disabled, keeping original text")
            return text
        try:
            rewritten = await asyncio.wait_for(
                self._rewrite_final_text(text, language),
                timeout=_GUARD_TIMEOUT_SECONDS,
            )
        except Exception as e:
            logger.warning(f"Failed to correct final delivery language, keeping original text: {e}")
            self._record_reply_language(language, "rewrite_failed")
            return text
        rewritten = (rewritten or "").strip()
        if rewritten and check_reply_language(language, rewritten):
            logger.info(f"Final delivery language corrected to {language} ({len(rewritten)} chars)")
            self._record_reply_language(language, "rewritten")
            return rewritten
        self._record_reply_language(language, "rewrite_failed")
        return text

    async def _rewrite_final_text(self, text: str, language: str) -> str:
        """按目标语言重写最终交付正文（仅纠偏开启时调用）"""
        instruction = _GUARD_REWRITE_INSTRUCTION.get(language, _GUARD_REWRITE_INSTRUCTION["en"])
        response = await self._invoke_llm(
            [{"role": "user", "content": instruction.format(text=text)}],
            format=None,
            tools_enabled=False,
        )
        return (response.get("content") or "").strip()

    async def _invoke_summarize_llm(
        self,
        query: str,
        progress_notifier: Optional[Callable[[str], Awaitable[None]]] = None,
        language: Optional[str] = None,
    ) -> Dict[str, Any]:
        """summarize专用LLM调用(有界等待+周期心跳,会话9843490e实锤防御)

        与执行轮次调用的差异:
        - wait_for总上界(_SUMMARIZE_LLM_TIMEOUT_SECONDS)严格小于任务无事件
          看门狗超时(300s): 非流式调用挂死时读超时与看门狗相等会竞态误杀,
          此处超时抛asyncio.TimeoutError由summarize转ErrorEvent走兜底交付;
        - 周期心跳: 等待期间经progress_notifier发布进度事件(契约同ShellTool),
          重置看门狗计时器, 覆盖前置阶段耗时较长导致的裕量不足。

        Args:
            query: 汇总提示词
            progress_notifier: 周期进度发布器(可选)
            language: 工作语言(心跳文案按此渲染;None=中文)
        """
        heartbeat_task: Optional[asyncio.Task] = None
        if progress_notifier is not None:
            heartbeat_text = status_text("summarize_heartbeat", language)

            async def _heartbeat_loop() -> None:
                # 先等待再发布: 正常快速返回(秒级)的调用不产生冗余心跳事件
                while True:
                    await asyncio.sleep(_SUMMARIZE_HEARTBEAT_SECONDS)
                    try:
                        await progress_notifier(heartbeat_text)
                    except Exception as e:
                        # 心跳失败(Redis不可达等)不阻断汇总主流程
                        logger.warning(f"Failed to publish summarize progress heartbeat (does not affect summary): {e}")

            heartbeat_task = asyncio.create_task(_heartbeat_loop())

        try:
            return await asyncio.wait_for(
                self._invoke_llm(
                    [{"role": "user", "content": query}],
                    format=None,
                    tools_enabled=False,
                ),
                timeout=_SUMMARIZE_LLM_TIMEOUT_SECONDS,
            )
        finally:
            if heartbeat_task is not None:
                heartbeat_task.cancel()

    async def summarize(
        self,
        known_files: list[str] | None = None,
        progress_notifier: Optional[Callable[[str], Awaitable[None]]] = None,
        language: Optional[str] = None,
    ) -> AsyncGenerator[BaseEvent, None]:
        """非流式汇总历史消息并生成最终回复（JSON解析）

        SUMMARIZE_PROMPT要求LLM返回JSON {message, attachments},
        解析后构造最终MessageEvent(is_final=True)交付。
        JSON解析失败时降级为原始文本+已知文件列表。

        Args:
            known_files: 已知需要交付给用户的文件路径列表
            progress_notifier: 长等待进度发布器(可选,契约同ShellTool):
                调用期间周期发布心跳事件重置任务无事件看门狗计时器,
                防止慢速/挂死LLM调用被300s硬超时误杀(会话9843490e实锤)。
        """
        files_text = pick_localized("（无）", "(none)", language)
        if known_files:
            files_text = "\n".join(f"  - {fp}" for fp in known_files)

        # 末步结果晋升: 执行阶段已抑制该结果的中间气泡(防同一内容输出两遍),
        # 此处原样作为最终消息交付一次; 有交付文件时仍走汇总LLM以生成文件交付说明
        promoted = self.take_promoted_final_answer()
        if promoted and not known_files:
            promoted_text, _ = sanitize_delivery_json(promoted)
            promoted_text = await self._guard_final_text(promoted_text, language)
            logger.info(
                f"Summary reuses last-step result as final answer ({len(promoted_text)} chars), skipping summarize LLM call"
            )
            async for evt in self._stream_final_answer(promoted_text):
                yield evt
            return

        # 按本次工作语言选择提示词包：总结是最容易沿用上下文语言的环节
        query = self._build_summarize_query(files_text, language)

        try:
            message = await self._invoke_summarize_llm(query, progress_notifier, language)
        except asyncio.TimeoutError:
            logger.error(
                f"Summarize LLM call timed out (>{_SUMMARIZE_LLM_TIMEOUT_SECONDS}s), "
                f"falling back to step-result delivery"
            )
            yield ErrorEvent(
                error=pick_localized(
                    f"AI模型汇总超时(>{_SUMMARIZE_LLM_TIMEOUT_SECONDS}秒),已启用步骤结果兜底交付",
                    f"The AI summary timed out (>{_SUMMARIZE_LLM_TIMEOUT_SECONDS}s); delivering from "
                    f"step results as a fallback.",
                    language,
                )
            )
            return
        except Exception as e:
            logger.error(f"Summarize LLM call failed: {str(e)}")
            yield ErrorEvent(error=pick_localized(
                f"AI模型汇总失败，请重试: {str(e)[:100]}",
                f"The AI summary failed; please retry: {str(e)[:100]}",
                language,
            ))
            return

        if not message or not message.get("content"):
            yield ErrorEvent(error=pick_localized(
                "Agent未能生成有效汇总内容",
                "The agent could not generate a valid summary.",
                language,
            ))
            return

        raw_content = message["content"]
        try:
            parsed_obj = await self._json_parser.invoke(raw_content)
            parsed_message = Message.model_validate(parsed_obj)
            final_message = parsed_message.message or pick_localized(
                "任务已完成。", "The task is complete.", language,
            )
            llm_attachments = parsed_message.attachments or []
        except Exception as e:
            # 整体JSON解析失败: LLM可能输出"执行轨迹正文+末尾JSON"混合体
            # (会话10ea58f0), 先从混合文本恢复末尾{message,attachments}载荷,
            # 避免降级为含执行轨迹与交付JSON泄漏块的raw_content全文
            recovered_message, recovered_attachments = recover_message_payload(raw_content)
            if recovered_message:
                logger.info("Overall summary JSON parsing failed, recovered trailing message payload from mixed text")
                final_message = recovered_message
                llm_attachments = recovered_attachments
            else:
                logger.warning(f"Summary JSON parsing failed, falling back to raw text: {str(e)}")
                final_message = raw_content or pick_localized(
                    "任务已完成，但无法生成结构化总结。",
                    "The task is complete, but no structured summary could be generated.",
                    language,
                )
                llm_attachments = []

        # 交付验收(防线单一入口,会话21503702/9843490e/24008e50/69f627ac防线收敛):
        # 对解析成功/载荷恢复/纯文本降级全路径统一"清洗+判定"——heredoc命令段
        # 剥离后残留为空(纯命令段)或命中确定性判废判据(短命令/命令污染/超长
        # 内联脚本)即走ErrorEvent→flow层步骤结果兜底;概率性漂移倾向仅作观测
        # 信号上报指标(不拦截),新形态先可观测再依数据升级为拦截。
        final_message, verdict = evaluate_final_message(final_message)
        if not verdict.accepted:
            # 判废文案原因感知: 命令类→命令漂移;失控重复→重复异常;其余→内容为空
            command_reasons = ("shell_command", "command_blob", "inline_script")
            detail = pick_localized(
                "疑似命令文本漂移" if verdict.reason in command_reasons
                or (verdict.reason == "empty" and verdict.command_stripped)
                else ("内容重复异常" if verdict.reason == "repetition" else "内容为空"),
                "suspected shell-command drift" if verdict.reason in command_reasons
                or (verdict.reason == "empty" and verdict.command_stripped)
                else ("duplicate content" if verdict.reason == "repetition" else "empty content"),
                language,
            )
            logger.warning(
                f"Final summary text rejected (reason={verdict.reason}), falling back to step-result delivery: {final_message[:120]}"
            )
            yield ErrorEvent(error=pick_localized(
                f"汇总内容异常({detail}),已启用步骤结果兜底交付",
                f"The summary content was rejected ({detail}); delivering from step results as a fallback.",
                language,
            ))
            return

        # 交付JSON泄漏清洗(会话24008e50): LLM可能把工具交付schema
        # {"success","result","attachments"}复述进正文(上下文模仿漂移),
        # 剥离泄漏块并将其中attachments提升为正式附件
        final_message, leaked_attachments = sanitize_delivery_json(final_message)
        final_message = await self._guard_final_text(final_message, language)

        # 附件合并策略(会话21503702实锤修复): LLM显式声明(含泄漏提升)非空时
        # 以声明为准,严禁与known_files无条件合并——known_files是全量同步文件,
        # LLM正确声明"唯一交付物"仍被稀释成6附件(4上传原件+2版本交付物)。
        # 空声明时才以known_files兜底(与flow层空附件自动填充语义对齐)。
        declared_files = list(dict.fromkeys(llm_attachments + leaked_attachments))
        all_files = declared_files if declared_files else list(known_files or [])
        attachments = [File(filepath=fp) for fp in all_files]

        # 汇总最终答案走流式切片,统一前后端交互契约
        # 附件随最终片(is_final=True)交付,增量片段(is_streaming=True)不携带附件
        async for evt in self._stream_final_answer(final_message, attachments=attachments):
            yield evt