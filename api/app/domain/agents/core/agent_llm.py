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

"""Agent LLM 调用：非流式、流式累积与失败降级。

负责一次 LLM 调用的记忆前置处理与压力压缩、参数装配、非流式重试与错误修复、
流式分片累积、思考增量推送以及流式失败时的非流式降级。
"""
import asyncio
import logging
from dataclasses import dataclass, field
from typing import Any, AsyncGenerator, Dict, List, Optional

from app.domain.ports.llm.llm import LLMStreamChunk, REASONING_BACKFILL_PLACEHOLDER
from app.domain.ports.llm.dsml_parser import strip_dsml_artifacts
from app.domain.sessions.models.event import MessageEvent

logger = logging.getLogger(__name__)

def _merge_streaming_tool_calls(
    accumulated: List[Dict[str, Any]],
    delta_tool_calls: List[Dict[str, Any]],
) -> None:
    """将流式tool_calls增量合并到累积列表(流式改造)

    OpenAI SDK流式响应中,delta.tool_calls按index分片返回:
    - 首个分片: {index:0, id:"call_xxx", type:"function", function:{name:"web_search", arguments:""}}
    - 后续分片: {index:0, function:{arguments:'{"query":'}}
    - 末尾分片: {index:0, function:{arguments:'"hello"}'}}

    合并逻辑: 按index累积,id/type/function.name首次出现时设置,function.arguments累加。

    Args:
        accumulated: 累积的tool_calls列表(就地修改)
        delta_tool_calls: 本次chunk的tool_calls增量
    """
    for delta_tc in delta_tool_calls:
        idx = delta_tc.get("index", 0)
        # 扩展列表到idx位置(填充空占位)
        while len(accumulated) <= idx:
            accumulated.append({
                "id": "",
                "type": "function",
                "function": {"name": "", "arguments": ""},
            })
        tc = accumulated[idx]
        if delta_tc.get("id"):
            tc["id"] = delta_tc["id"]
        if delta_tc.get("type"):
            tc["type"] = delta_tc["type"]
        delta_func = delta_tc.get("function", {})
        if delta_func.get("name"):
            tc["function"]["name"] = delta_func["name"]
        if delta_func.get("arguments"):
            tc["function"]["arguments"] += delta_func["arguments"]


@dataclass
class _StreamAccumulator:
    """流式响应累积状态（单次调用内使用，不跨调用保留）"""

    content: str = ""
    reasoning: str = ""
    tool_calls: List[Dict[str, Any]] = field(default_factory=list)
    cleaned_content: str = ""


class AgentLlmMixin:
    """Agent LLM 调用与流式事件职责"""

    async def _apply_memory_pressure_controls(self) -> None:
        """按 token 压力与压缩策略执行紧急/主动/条数兜底压缩"""
        # 预测token压力,根据压缩策略决定是否主动压缩(自适应压缩策略)
        pressure = self._memory.predict_token_pressure(
            self._token_counter, self._context_window,
        )
        if pressure["should_emergency_compress"]:
            logger.warning(
                f"Agent[{self.name}] token pressure critical "
                f"({pressure['projected_ratio']:.1%}), performing emergency compression"
            )
            await self._overflow_recovery()
            if self._metrics:
                self._metrics.increment("emergency_compression_count")
        elif pressure["should_proactive_compress"] and self._should_proactive_compress():
            logger.info(
                f"Agent[{self.name}] token pressure {pressure['pressure_level']} "
                f"({pressure['projected_ratio']:.1%}), performing proactive compression"
            )
            await self.compact_memory()
            if self._metrics:
                self._metrics.increment("compression_count")
        elif self._memory.should_compress(threshold=0.5):
            # 消息条数兜底
            await self.compact_memory()
            if self._metrics:
                self._metrics.increment("compression_count")

        if self._memory.is_context_overflow():
            await self._overflow_recovery()
            if self._metrics:
                self._metrics.increment("emergency_compression_count")

    def _build_llm_call_params(
            self, tools_enabled: bool, tool_choice: Optional[str],
    ):
        """构建一次调用的 tools/tool_choice 参数（空工具不传 tool_choice）"""
        # tools_enabled=False时(如summarize)不传递tools/tool_choice,
        # 强制LLM生成文本内容而非工具调用
        active_tools = self._get_available_tools() if tools_enabled else None
        # 工具装配为空时同tools_enabled=False语义: 不传tools/tool_choice
        # (规划器_planner._get_available_tools返回[],携带tool_choice
        # 而无工具schema会触发API 400)
        if not active_tools:
            active_tools = None
        # tool_choice优先级: 调用方传入 > Agent默认 > None
        # 用于多模态步骤等需要强制工具调用的场景
        active_tool_choice = (tool_choice or self._tool_choice) if active_tools is not None else None
        return active_tools, active_tool_choice

    def _record_llm_success_metrics(self, content: Optional[str]) -> None:
        """LLM 成功响应指标埋点（调用计数与 token 估算）"""
        # 可观测性: LLM成功响应埋点(计数+token估算)
        if not self._metrics:
            return
        self._metrics.increment("llm_call_count")
        if self._token_counter:
            try:
                in_tokens = self._token_counter.count_messages(
                    self._memory.get_messages()
                )
                out_tokens = self._token_counter.count_messages(
                    [{"role": "assistant", "content": content or ""}]
                )
                self._metrics.increment("llm_token_input_total", in_tokens)
                self._metrics.increment("llm_token_output_total", out_tokens)
            except Exception as e:
                logger.debug(f"failed to record token count (fallback ignored): {e}")

    def _build_filtered_assistant_message(self, message: Dict[str, Any]) -> Dict[str, Any]:
        """按契约过滤 assistant 消息字段（工具调用保留 reasoning 占位与工具截断）"""
        if message.get("role") != "assistant":
            # 10.非AI消息则记录日志并存储message
            logger.warning(f"cannot confirm message role from LLM response: {message.get('role')}")
            return message

        # 构建过滤后的assistant消息，保留必要字段
        filtered_message = {"role": "assistant", "content": message.get("content")}
        if message.get("tool_calls"):
            # 工具调用场景：必须保留非空reasoning_content，否则DeepSeek V4 API返回400
            # (会话5d1d1967: 强制轮thinking关闭时响应无rc,空串也会被网关拒绝,
            #  缺失/空时写入非空占位,保障后续thinking请求回放安全)
            # 工具并行执行: 并行启用时保留全部tool_calls,否则截断为单工具(保持向后兼容)
            if self._parallel_enabled:
                filtered_message["tool_calls"] = message.get("tool_calls")
            else:
                filtered_message["tool_calls"] = message.get("tool_calls")[:1]
            reasoning_content = message.get("reasoning_content")
            if not isinstance(reasoning_content, str) or not reasoning_content:
                reasoning_content = REASONING_BACKFILL_PLACEHOLDER
            filtered_message["reasoning_content"] = reasoning_content
        elif "reasoning_content" in message and message.get("reasoning_content"):
            # 非工具调用场景：仅保留非空的reasoning_content
            filtered_message["reasoning_content"] = message.get("reasoning_content")
        return filtered_message

    async def _persist_assistant_message(self, filtered_message: Dict[str, Any]) -> None:
        """写入 assistant 消息到记忆、驱逐临时浏览器数据并刷盘"""
        # 11.将消息添加到记忆中
        await self._add_to_memory([filtered_message])
        # LLM调用后驱逐浏览器临时数据: 截图+页面快照仅在当前决策时需要,不持久化到记忆
        # 根因(会话392252b6): 多次browser_view截图累积~15K tokens,
        # 挤占有效上下文,LLM陷入"view空→console_exec→navigate"循环(44次操作)
        # 扩展(参考9e1e5363): 页面快照(interactive_elements/ref_map/content)同样
        # 为临时数据,决策后应驱逐,避免旧快照过期(ref漂移)导致LLM误操作
        if self._memory:
            self._memory.evict_image_data()
            self._memory.evict_browser_view_content()
        # Batch 33: LLM调用边界统一刷盘
        await self._flush_memory()

    async def _recover_from_llm_error(self, error_detail: str, attempt: int) -> None:
        """按错误类型执行压缩/记忆修复/配对修复或退避，供下一次重试"""
        if "context_length_exceeded" in error_detail or "maximum context" in error_detail.lower():
            logger.warning(f"LLM context overflow, performing emergency compression before retry (attempt {attempt + 1}/{self._agent_config.max_retries})")
            await self._overflow_recovery()
            return
        # DeepSeek V4思考模式：reasoning_content缺失导致400错误时自动修复
        if "400" in error_detail and "reasoning_content" in error_detail.lower():
            logger.warning(f"missing reasoning_content caused 400 error, attempting memory repair before retry (attempt {attempt + 1}/{self._agent_config.max_retries})")
            await self._repair_missing_reasoning()
            return
        # tool消息配对破坏导致400错误时,清理孤立tool消息后重试
        # 根因: emergency_compact等操作破坏assistant(tool_calls)→tool配对
        # 覆盖两类错误模式:
        # 1. "must be a response to a preceding message" — 孤立tool消息(无配对assistant)
        # 2. "insufficient tool messages following tool_calls message" /
        #    "must be followed by tool messages responding to each 'tool_call_id'"
        #    — assistant(tool_calls)的某些tool_call_id无对应tool消息
        err_lower = error_detail.lower()
        if "400" in error_detail and (
            "must be a response to a preceding message" in err_lower
            or "insufficient tool messages" in err_lower
            or "must be followed by tool messages" in err_lower
        ):
            logger.warning(
                f"broken tool message pairing caused 400 error, performing pairing repair before retry "
                f"(attempt {attempt + 1}/{self._agent_config.max_retries})"
            )
            await self._repair_tool_message_pairing()
            return
        logger.error(f"error calling language model (attempt {attempt + 1}/{self._agent_config.max_retries}): {error_detail}")
        await asyncio.sleep(self._retry_interval)

    async def _invoke_llm(
            self,
            messages: List[Dict[str, Any]],
            format: Optional[str] = None,
            tools_enabled: bool = True,
            tool_choice: Optional[str] = None,
    ) -> Dict[str, Any]:
        """调用语言模型并处理记忆内容

        新增tools_enabled参数,summarize等纯文本场景设为False,
              禁用工具传递,防止LLM返回tool_calls而非content。
        新增tool_choice参数,允许调用方临时覆盖Agent默认的tool_choice,
        用于强制工具调用场景(如多模态步骤LLM在JSON模式下不产出tool_calls时)。
        """
        await self._add_to_memory(messages)
        await self._apply_memory_pressure_controls()

        response_format = {"type": format} if format else None

        error = ""
        for attempt in range(self._agent_config.max_retries):
            try:
                active_tools, active_tool_choice = self._build_llm_call_params(
                    tools_enabled, tool_choice,
                )
                # 可观测性: LLM调用计时+计数埋点(上下文token规模在调用前采样)
                self._observe_context_tokens()
                timer = self._metrics.start_timer("llm_invoke") if self._metrics else None
                try:
                    message = await self._llm.invoke(
                        messages=self._memory.get_messages(),
                        tools=active_tools,
                        response_format=response_format,
                        tool_choice=active_tool_choice,
                    )
                finally:
                    if timer:
                        timer.__exit__(None, None, None)

                if (message.get("role") == "assistant"
                        and not message.get("content")
                        and not message.get("tool_calls")):
                    logger.warning("LLM returned empty content, retrying")
                    await self._add_to_memory([
                        {"role": "assistant", "content": ""},
                        {"role": "user", "content": "AI无响应内容，请继续。"}
                    ])
                    await asyncio.sleep(self._retry_interval)
                    continue

                if message.get("role") == "assistant":
                    self._record_llm_success_metrics(message.get("content"))
                filtered_message = self._build_filtered_assistant_message(message)
                await self._persist_assistant_message(filtered_message)
                return filtered_message
            except Exception as e:
                error = str(e) or type(e).__name__
                await self._recover_from_llm_error(error, attempt)

        if not error:
            error = "未知错误"
        # Batch 33: LLM调用边界统一刷盘(抛出前持久化已累积的变更)
        await self._flush_memory()
        raise RuntimeError(f"调用语言模型失败, 已达到最大重试次数({self._agent_config.max_retries}): {error}")

    def _accumulate_stream_chunk(
            self, acc: _StreamAccumulator, chunk: LLMStreamChunk,
    ) -> List[MessageEvent]:
        """累积单个流式分片，返回需实时推送的思考增量事件"""
        events: List[MessageEvent] = []
        # 实时推送delta_reasoning（真正流式，而非伪流式）
        if chunk.delta_reasoning:
            acc.reasoning += chunk.delta_reasoning
            if self._surface_thinking:
                events.append(MessageEvent(
                    message=chunk.delta_reasoning,
                    is_thinking=True,
                    is_streaming=True,
                ))
        # 累积delta_content（不直推前端，避免JSON片段乱码）
        if chunk.delta_content:
            acc.content += chunk.delta_content
        # 累积delta_tool_calls（按index合并分片）
        if chunk.delta_tool_calls:
            _merge_streaming_tool_calls(acc.tool_calls, chunk.delta_tool_calls)
        return events

    def _build_stream_message(self, acc: _StreamAccumulator) -> Dict[str, Any]:
        """由流式累积结果构建完整 assistant 消息（清洗 DSML 与空参诊断）"""
        # 4.构建完整message
        cleaned_content = strip_dsml_artifacts(acc.content) if acc.content else ""
        acc.cleaned_content = cleaned_content

        if not cleaned_content and not acc.tool_calls:
            logger.warning(f"Agent[{self.name}] LLM streaming response had empty content")

        filtered_message: Dict[str, Any] = {"role": "assistant", "content": cleaned_content}

        if acc.tool_calls:
            # 流式诊断: 检测空参数tool_call(流式累积可能丢失arguments分片)
            empty_arg_calls = [
                tc for tc in acc.tool_calls
                if not tc.get("function", {}).get("arguments")
            ]
            if empty_arg_calls:
                logger.warning(
                    f"Agent[{self.name}] detected {len(empty_arg_calls)} tool_calls with empty arguments, "
                    f"function names: {[tc['function']['name'] for tc in empty_arg_calls]}, "
                    f"possibly due to lost argument fragments in streaming accumulation or abnormal LLM output"
                )
            if self._parallel_enabled:
                filtered_message["tool_calls"] = acc.tool_calls
            else:
                filtered_message["tool_calls"] = acc.tool_calls[:1]
            if acc.reasoning:
                filtered_message["reasoning_content"] = acc.reasoning
        elif acc.reasoning:
            filtered_message["reasoning_content"] = acc.reasoning
        return filtered_message

    async def _stream_fallback_events(
            self,
            accumulated_reasoning: str,
            format: Optional[str],
            tools_enabled: bool,
            tool_choice: Optional[str],
    ) -> AsyncGenerator[Any, None]:
        """流式失败降级：非流式补全并按既有规则推送思考事件与完整消息"""
        try:
            # 传入空messages: messages已在上方_add_to_memory添加到内存,
            # _invoke_llm([])不会重复添加,直接使用self._memory.get_messages()调用LLM
            message = await self._invoke_llm(
                [], format, tools_enabled, tool_choice,
            )
            # 降级场景思考内容推送:
            # - 流式已推送部分delta_reasoning → 推送最终聚合事件(标记流式结束)
            # - 流式未推送delta_reasoning → 使用_stream_thinking伪流式推送完整reasoning
            if accumulated_reasoning and self._surface_thinking:
                # 网关可能回显历史消息中存储侧回填的占位符作为delta_reasoning
                # (会话73a05bda实锤: 重试轮次delta即占位全文),与降级伪流式
                # 路径同规则过滤,防占位假思考落库
                if accumulated_reasoning != REASONING_BACKFILL_PLACEHOLDER:
                    yield MessageEvent(
                        message=accumulated_reasoning,
                        is_thinking=True,
                        is_final=True,
                    )
            elif not accumulated_reasoning:
                # 降级响应的reasoning_content可能已被_invoke_llm存储侧回填为
                # REASONING_BACKFILL_PLACEHOLDER(仅供LLM回放,防网关400)。
                # 伪流式推送必须过滤占位符,否则"（历史轮次思考占位）"会作为
                # 假思考块落库+推前端,穿插在工具轮次中间(会话26e4858d实锤)。
                _rc = message.get("reasoning_content") or ""
                if _rc and _rc != REASONING_BACKFILL_PLACEHOLDER:
                    async for evt in self._stream_thinking(_rc):
                        yield evt
            yield message
        except Exception as fallback_err:
            logger.error(f"Agent[{self.name}] non-streaming fallback also failed: {str(fallback_err)}")
            raise

    async def _stream_llm_invoke(
            self,
            messages: List[Dict[str, Any]],
            format: Optional[str] = None,
            tools_enabled: bool = True,
            tool_choice: Optional[str] = None,
    ) -> AsyncGenerator[Any, None]:
        """流式调用LLM，实时推送delta_reasoning，最后yield完整message(流式改造)

        与_invoke_llm功能一致，但使用流式API调用LLM。
        核心改进：在LLM生成过程中，实时yield MessageEvent(is_thinking=True, is_streaming=True)
        推送delta_reasoning，让用户在LLM生成过程中即可看到思考过程，大幅降低感知时延。

        异常降级: 流式调用失败时，降级到非流式_invoke_llm，通过_stream_thinking推送思考内容。
        降级时传入空messages(避免重复添加),_invoke_llm使用已添加到内存的messages调用LLM。

        Args:
            messages: 要添加到记忆的消息列表
            format: 响应格式(None用Agent默认)
            tools_enabled: 是否启用工具调用
            tool_choice: 工具选择策略覆盖

        Yields:
            MessageEvent(is_thinking=True, is_streaming=True): delta_reasoning增量片段
            MessageEvent(is_thinking=True, is_final=True): 最终聚合思考事件(写DB)
            Dict[str, Any]: 完整的assistant消息(含content/reasoning_content/tool_calls)
        """
        # 1.内存管理（与_invoke_llm一致）
        await self._add_to_memory(messages)
        await self._apply_memory_pressure_controls()

        # 2.构建调用参数
        response_format = {"type": format} if format else None
        active_tools, active_tool_choice = self._build_llm_call_params(tools_enabled, tool_choice)

        # 3.流式调用LLM
        acc = _StreamAccumulator()

        # 可观测性: 流式调用前的上下文token规模采样
        self._observe_context_tokens()
        timer = self._metrics.start_timer("llm_invoke") if self._metrics else None

        try:
            async for chunk in self._llm.astream(
                messages=self._memory.get_messages(),
                tools=active_tools,
                response_format=response_format,
                tool_choice=active_tool_choice,
                keep_response_format=True,
            ):
                for event in self._accumulate_stream_chunk(acc, chunk):
                    yield event

            if timer:
                timer.__exit__(None, None, None)

            # 4.构建完整message
            filtered_message = self._build_stream_message(acc)

            # 可观测性: LLM成功响应埋点
            self._record_llm_success_metrics(acc.cleaned_content)

            # 5.将完整message添加到内存
            await self._persist_assistant_message(filtered_message)

            # 6.推送最终思考事件（is_final=True，写DB，前端替换累积结果）
            if acc.reasoning and self._surface_thinking:
                yield MessageEvent(
                    message=acc.reasoning,
                    is_thinking=True,
                    is_final=True,
                )

            # 7.yield完整message（调用方据此继续处理工具调用/最终答案）
            yield filtered_message

        except Exception as e:
            if timer:
                timer.__exit__(None, None, None)

            # 降级到非流式_invoke_llm
            logger.warning(
                f"Agent[{self.name}] streaming LLM call failed, falling back to non-streaming: {str(e)[:200]}"
            )
            async for event in self._stream_fallback_events(
                acc.reasoning, format, tools_enabled, tool_choice,
            ):
                yield event

    def _observe_context_tokens(self) -> None:
        """记录本次LLM调用的上下文token规模(E4验收口径: 上下文组装完成、调用上游前)

        计数失败一律降级忽略——可观测性埋点绝不阻断LLM调用。
        """
        if not self._token_counter:
            return
        try:
            from app.core.metrics import observe_llm_context_tokens
            tokens = self._token_counter.count_messages(self._memory.get_messages())
            observe_llm_context_tokens(self.name, tokens)
        except Exception as e:
            logger.debug(f"Agent[{self.name}] failed to record context token scale (fallback ignored): {e}")

    async def _invoke_llm_stream(self, messages: List[Dict[str, Any]]) -> AsyncGenerator[LLMStreamChunk, None]:
        """流式调用LLM，逐块yield LLMStreamChunk

        仅用于自然语言输出场景（如summarize），不传tools/tool_choice/response_format。
        负责记忆管理：添加用户消息 + 流式成功完成后添加完整assistant消息。
        流式中途异常时不写入assistant消息，调用方可降级到 _invoke_llm([]) 重试。
        """
        await self._add_to_memory(messages)

        # 预测token压力,主动压缩
        pressure = self._memory.predict_token_pressure(
            self._token_counter, self._context_window,
        )
        if pressure["should_emergency_compress"]:
            await self._overflow_recovery()
        elif pressure["should_proactive_compress"]:
            await self.compact_memory()
        elif self._memory.should_compress(threshold=0.5):
            await self.compact_memory()
        if self._memory.is_context_overflow():
            await self._overflow_recovery()

        accumulated_content = ""
        accumulated_reasoning = ""

        async for chunk in self._llm.astream(messages=self._memory.get_messages()):
            if chunk.delta_content:
                accumulated_content += chunk.delta_content
            if chunk.delta_reasoning:
                accumulated_reasoning += chunk.delta_reasoning
            yield chunk

        # 流式成功完成后将完整assistant消息加入记忆
        # 清洗DSML标记,防止LLM异常输出的工具调用标记污染记忆
        if accumulated_content or accumulated_reasoning:
            cleaned_content = strip_dsml_artifacts(accumulated_content) if accumulated_content else ""
            if cleaned_content or accumulated_reasoning:
                assistant_msg: Dict[str, Any] = {"role": "assistant", "content": cleaned_content}
                if accumulated_reasoning:
                    assistant_msg["reasoning_content"] = accumulated_reasoning
                await self._add_to_memory([assistant_msg])
        # Batch 33: LLM调用边界统一刷盘(流式输出完成后)
        await self._flush_memory()

