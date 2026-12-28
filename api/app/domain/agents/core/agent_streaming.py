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

"""Agent 流式输出：最终答案与思考内容的切片推送。

将完整文本按配置切片为 MessageEvent 增量与最终事件，承接前后端流式契约；
不持有独立状态，读取原 Agent 实例配置与名称。
"""
import asyncio
import logging
from typing import TYPE_CHECKING, AsyncGenerator, List, Optional

from app.domain.sessions.models.event import MessageEvent

if TYPE_CHECKING:
    from app.domain.files.models.file import File

logger = logging.getLogger(__name__)


class AgentStreamingMixin:
    """Agent 最终答案与思考切片推送职责"""

    async def _stream_final_answer(
            self,
            content: str,
            attachments: Optional[List["File"]] = None,
            content_is_json: bool = False,
    ) -> AsyncGenerator[MessageEvent, None]:
        """将最终答案切片流式推送()

        前后端交互契约:
        - 先逐片 yield MessageEvent(is_streaming=True, message=delta):增量片段仅推 SSE,
          AgentTaskRunner._put_and_add_event 检测 is_streaming=True 时跳过 DB 写入
        - 最后 yield MessageEvent(is_final=True, message=完整内容, attachments=附件):
          最终答案写库,前端据此替换或确认流式累积结果,附件随最终答案交付
        - 切片过程异常时降级为一次性返回完整内容(is_final=True)

        切片策略:
        - 优先按句末标点(。!?.\n)切片,保证语义完整
        - 单片字符数区间 [min_chars, max_chars],超过上限时强制断句
        - 切片间 sleep(delay_ms),模拟流式节奏,避免前端渲染压力

        Args:
            content: 完整最终答案文本(已 strip_dsml_artifacts 清洗)
            attachments: 随最终答案交付的附件列表,仅在 is_final=True 的最终片中携带
            content_is_json: content 是否为 JSON 格式。JSON 内容不切片(切片会导致
                下游解析失败,如 PlannerAgent 的 Plan JSON 解析、ReActAgent 的
                Step JSON 解析)。由调用方根据 content 来源明确指定:
                - invoke() 最终答案路径: content 是 LLM 原始 JSON 输出 → True
                - summarize() 路径: content 是解析后的自然语言 → False(默认)
        """
        if not content:
            yield MessageEvent(message="", is_final=True, attachments=attachments or [])
            return

        cfg = self._agent_config
        # 配置关闭时一次性返回完整内容
        if not cfg.stream_final_answer:
            yield MessageEvent(message=content, is_final=True, attachments=attachments or [])
            return

        # JSON 内容不切片: JSON 切片会导致每个 is_streaming 片段不是有效 JSON,
        # 下游解析失败触发降级(如 PlannerAgent 重复创建降级 Plan "我将为您处理这个任务。"),
        # 污染 SSE 事件流并产生大量重复消息
        if content_is_json:
            yield MessageEvent(message=content, is_final=True, attachments=attachments or [])
            return

        try:
            chunks = self._split_content_into_chunks(
                content,
                min_chars=cfg.stream_chunk_min_chars,
                max_chars=cfg.stream_chunk_max_chars,
            )
            delay_seconds = cfg.stream_chunk_delay_ms / 1000.0
            for chunk in chunks:
                if chunk:
                    yield MessageEvent(message=chunk, is_streaming=True)
                    if delay_seconds > 0:
                        await asyncio.sleep(delay_seconds)
            # 最终完整内容(供前端替换累积结果,后端写库),附件随最终片交付
            yield MessageEvent(
                message=content,
                is_final=True,
                attachments=attachments or [],
            )
        except Exception as e:
            logger.warning(
                f"Agent[{self.name}] streaming chunking raised an error, falling back to one-shot return: {e}"
            )
            yield MessageEvent(
                message=content,
                is_final=True,
                attachments=attachments or [],
            )

    async def _stream_thinking(self, reasoning: str) -> AsyncGenerator[MessageEvent, None]:
        """将思考内容(reasoning_content)切片流式推送(改进A)

        前后端交互契约(仿 _stream_final_answer 的「chunk + final」模式):
        - 先逐片 yield MessageEvent(is_thinking=True, is_streaming=True): 增量片段仅推 SSE,
          AgentTaskRunner._put_and_add_event 检测 is_streaming=True 时跳过 DB 写入,
          前端 appendEventWithStreaming 按 is_thinking 分组累积
        - 最后 yield MessageEvent(is_thinking=True, is_final=True): 最终聚合思考事件写 DB,
          前端据此替换流式累积结果; 历史回放时仅此事件可见,实现思考数据永驻
        - is_thinking=True: PlannerAgent/ReActAgent 守卫据此跳过 Plan/Step JSON 解析

        配置关闭(stream_thinking=False或LLM思考模式关闭)或无内容时静默返回(降级为现状不推送)。
        切片过程异常时静默降级(不抛出,不影响主流程)。
        """
        if not reasoning or not self._surface_thinking:
            return
        try:
            cfg = self._agent_config
            chunks = self._split_content_into_chunks(
                reasoning,
                min_chars=cfg.stream_chunk_min_chars,
                max_chars=cfg.stream_chunk_max_chars,
            )
            delay_seconds = cfg.stream_chunk_delay_ms / 1000.0
            for chunk in chunks:
                if chunk:
                    yield MessageEvent(message=chunk, is_thinking=True, is_streaming=True)
                    if delay_seconds > 0:
                        await asyncio.sleep(delay_seconds)
            # 最终聚合思考事件(is_streaming=False → 写DB,历史回放可见; is_final=True → 前端替换累积)
            yield MessageEvent(message=reasoning, is_thinking=True, is_final=True)
        except Exception as e:
            logger.warning(f"Agent[{self.name}] thinking chunking raised an error, skipped as fallback: {e}")

    @staticmethod
    def _split_content_into_chunks(
            content: str, min_chars: int, max_chars: int
    ) -> List[str]:
        """将文本按句末标点切片为符合长度区间的片段

        算法:
        1. 按 sentence_end_chars(。!?\n)切分为句子单元
        2. 累积句子至 >= min_chars 时输出一片
        3. 单句超 max_chars 时按 max_chars 硬切(避免单片过长)

        Args:
            content: 待切片文本
            min_chars: 单片最小字符数
            max_chars: 单片最大字符数

        Returns:
            切片列表,每片为非空字符串
        """
        if not content:
            return []

        # 句末标点:中文句号/问号/感叹号/英文对应/换行符
        sentence_end_chars = "。!?\n"
        # 1.按句末标点切分,保留标点在句尾
        sentences: List[str] = []
        buf = []
        for ch in content:
            buf.append(ch)
            if ch in sentence_end_chars:
                sentences.append("".join(buf))
                buf = []
        if buf:
            sentences.append("".join(buf))

        # 2.累积句子至达到 min_chars 即输出
        chunks: List[str] = []
        current = ""
        for sentence in sentences:
            # 单句超过 max_chars 时硬切(长段落场景)
            if len(sentence) > max_chars:
                if current:
                    chunks.append(current)
                    current = ""
                for i in range(0, len(sentence), max_chars):
                    piece = sentence[i:i + max_chars]
                    if piece:
                        chunks.append(piece)
                continue

            # 累积句子,达到 min_chars 即输出
            if len(current) + len(sentence) <= max_chars:
                current += sentence
                if len(current) >= min_chars:
                    chunks.append(current)
                    current = ""
            else:
                # 加入当前句会超 max_chars: 先输出已累积内容,再起新片
                if current:
                    chunks.append(current)
                    current = ""
                current = sentence
                if len(current) >= min_chars:
                    chunks.append(current)
                    current = ""

        # 3.收尾: 剩余内容作为最后一片
        if current:
            chunks.append(current)

        return chunks
