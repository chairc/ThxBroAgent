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

"""Agent invoke 的工具批次执行与最终答案发射。

从 BaseAgent.invoke 拆出串行/并行工具调用路径、异步挂起终止、
最大迭代强制总结与最终答案流式事件发射，保持事件产出顺序与状态语义。
"""
import asyncio
import logging
from dataclasses import dataclass, field
from typing import Any, AsyncGenerator, Dict, List, Optional, Tuple

from app.domain.agents.models.tool_result import ToolResult
from app.domain.agents.tools.async_handle import is_async_suspend_result
from app.domain.ports.llm.dsml_parser import strip_dsml_artifacts
from app.domain.sessions.models.event import (
    BaseEvent,
    ErrorEvent,
    ToolEvent,
    ToolEventStatus,
)

logger = logging.getLogger(__name__)


@dataclass
class _ToolCallBatch:
    """单轮工具调用批次的产出与终止状态（每轮新建，不跨调用保留）"""

    tool_messages: List[Dict[str, Any]] = field(default_factory=list)
    suspended: bool = False


class AgentInvokeMixin:
    """Agent invoke 工具批次与最终答案职责"""

    async def _run_serial_tool_calls(
            self, tool_calls: List[Dict[str, Any]], batch: _ToolCallBatch,
    ) -> AsyncGenerator[BaseEvent, None]:
        """串行工具调用路径：CALLING → 执行 → CALLED → 组装 tool_message"""
        # 原串行路径(并行未启用或仅单工具调用) — 保持原语义,向後兼容
        # 重构: 解析逻辑提取到 _parse_tool_call,消除重复代码
        for tool_call in tool_calls:
            parsed = await self._parse_tool_call(tool_call)
            # 解析失败: 生成错误 tool_message,不产出 CALLING 事件
            if parsed.error_content is not None:
                batch.tool_messages.append(self._build_error_tool_message(parsed))
                continue
            # 正常路径: CALLING 事件 → 执行 → CALLED 事件
            yield ToolEvent(
                tool_call_id=parsed.tool_call_id,
                tool_name=parsed.tool.name,
                function_name=parsed.function_name,
                function_args=parsed.function_args,
                status=ToolEventStatus.CALLING,
            )
            result = await self._invoke_tool_with_failure_guard(
                parsed.tool, parsed.function_name, parsed.function_args,
                tool_call_id=parsed.tool_call_id,
            )
            yield ToolEvent(
                tool_call_id=parsed.tool_call_id,
                tool_name=parsed.tool.name,
                function_name=parsed.function_name,
                function_args=parsed.function_args,
                function_result=result,
                status=ToolEventStatus.CALLED,
                # Q3: 审批门禁决策附注(门禁关闭/read直通时None,契约只增不改)
                approval_decision=self._tool_approval_decision(parsed.function_name, parsed.function_args),
            )
            # E3异步工具事件化: 挂起标记结果 → 立即终止Agent循环(同并行路径)
            if is_async_suspend_result(result):
                batch.suspended = True
                return
            batch.tool_messages.append(self._build_tool_result_message(
                parsed, result,
                supports_images=self._llm_supports_images,
                max_len=self._get_dynamic_max_len(parsed.function_name),
            ))

    async def _run_parallel_tool_calls(
            self, tool_calls: List[Dict[str, Any]], batch: _ToolCallBatch,
    ) -> AsyncGenerator[BaseEvent, None]:
        """并行工具调用路径：解析+CALLING → 分类并行/串行执行 → CALLED+组装"""
        # 工具并行执行: 3阶段并行(阶段A: 解析+CALLING+分类 → 阶段B: 并行+串行执行 → 阶段C: CALLED+组装)
        parsed_calls = []  # [(tool_call_id, tool, function_name, function_args, original_index)]
        unknown_results = {}  # {original_index: error_msg_dict} — 未知工具直接进tool_messages,不出事件
        # 可观测性: 并行工具调用对数埋点(记录并行调用量)
        if self._metrics:
            self._metrics.increment(
                "parallel_tool_pairs",
                max(0, len(tool_calls) - 1),
            )

        # 阶段A: 解析参数 + 产出所有CALLING事件 + 分类工具
        # 重构: 解析逻辑提取到 _parse_tool_call,消除重复代码
        for idx, tool_call in enumerate(tool_calls):
            parsed = await self._parse_tool_call(tool_call)
            # 解析失败: 存入 unknown_results(不产出 CALLING 事件,阶段C 直接 append 错误 tool_message)
            if parsed.error_content is not None:
                unknown_results[idx] = self._build_error_tool_message(parsed)
                continue
            # 正常路径: 产出 CALLING 事件,加入待执行队列
            yield ToolEvent(
                tool_call_id=parsed.tool_call_id,
                tool_name=parsed.tool.name,
                function_name=parsed.function_name,
                function_args=parsed.function_args,
                status=ToolEventStatus.CALLING,
            )
            parsed_calls.append((parsed.tool_call_id, parsed.tool, parsed.function_name, parsed.function_args, idx))

        # 阶段B: 分类 + 并行执行可并行 + 串行执行不可并行
        parallel_entries, serial_entries, parallel_ids = self._partition_parallel_entries(parsed_calls)
        parallel_results, serial_results = await self._execute_tool_entries(parallel_entries, serial_entries)

        # 阶段C: 按原始顺序合并结果 + 产出CALLED事件 + 组装tool_messages
        merged = [(r[0], "normal", r) for r in parallel_results]
        merged.extend((r[0], "normal", r) for r in serial_results)
        merged.extend((idx, "unknown", err_msg) for idx, err_msg in unknown_results.items())
        merged.sort(key=lambda x: x[0])

        for _idx, kind, payload in merged:
            if kind == "unknown":
                batch.tool_messages.append(payload)
                continue
            _, tool_call_id, tool, function_name, function_args, result, err = payload
            if err is not None:
                result = ToolResult(success=False, message=f"工具执行异常: {err}")
            yield ToolEvent(
                tool_call_id=tool_call_id,
                tool_name=tool.name,
                function_name=function_name,
                function_args=function_args,
                function_result=result,
                status=ToolEventStatus.CALLED,
                # E2: 并行组CALLED携带分组大小,串行组保持None(契约只增不改)
                parallel_batch=len(parallel_entries) if tool_call_id in parallel_ids else None,
                # Q3: 审批门禁决策附注(门禁关闭/read直通时None,契约只增不改)
                approval_decision=self._tool_approval_decision(function_name, function_args),
            )
            # E3异步工具事件化: 挂起标记结果 → 立即终止Agent循环,
            # 不回喂LLM(会话转ASYNC_WAITING,由上层ReActAgent接管挂起事件)
            if is_async_suspend_result(result):
                batch.suspended = True
                return
            batch.tool_messages.append({
                "role": "tool",
                "tool_call_id": tool_call_id,
                "function_name": function_name,
                "content": self._build_tool_message_content(
                    result, function_name,
                    supports_images=self._llm_supports_images,
                    max_len=self._get_dynamic_max_len(function_name),
                ),
            })

    def _partition_parallel_entries(
            self, parsed_calls: List[Tuple[Any, ...]],
    ) -> Tuple[List[Tuple[Any, ...]], List[Tuple[Any, ...]], set]:
        """按工具并发分类切分并行/串行条目并记录并行利用率指标"""
        # 使用 partition() 支持参数级隔离(shell_execute 按 session_id 隔离)
        # 将 parsed_calls 转为 partition() 兼容格式,分类后映射回原 entry
        tc_formatted = [
            {"function": {"name": e[2], "arguments": e[3]}}
            for e in parsed_calls
        ]
        parallel_tcs, serial_tcs = self._concurrency_classifier.partition(tc_formatted)
        # 按 (function_name, function_args) 反查回原 entry,保持顺序
        parallel_entries, serial_entries = [], []
        serial_lookup = list(parsed_calls)  # 待匹配队列
        for tc in parallel_tcs:
            name = tc["function"]["name"]
            args = tc["function"]["arguments"]
            for i, e in enumerate(serial_lookup):
                if e[2] == name and e[3] == args:
                    parallel_entries.append(serial_lookup.pop(i))
                    break
        serial_entries = serial_lookup  # 剩余即为串行组

        # E2并行可观测: 并行组tool_call_id集合,阶段C为CALLED事件附parallel_batch元数据;
        # Prometheus按执行模式计数,并行利用率=parallel/(parallel+serial)在Grafana计算
        parallel_ids = {e[0] for e in parallel_entries}
        from app.core.metrics import AGENT_TOOL_PARALLEL_CALLS
        if parallel_entries:
            AGENT_TOOL_PARALLEL_CALLS.labels(mode="parallel").inc(len(parallel_entries))
        if serial_entries:
            AGENT_TOOL_PARALLEL_CALLS.labels(mode="serial").inc(len(serial_entries))
        return parallel_entries, serial_entries, parallel_ids

    async def _run_tool_entry(self, entry: Tuple[Any, ...], semaphore) -> Tuple[Any, ...]:
        """单个工具并行执行协程,异常隔离返回(不抛出,避免gather取消其他任务)"""
        tool_call_id, tool, function_name, function_args, idx = entry
        async with semaphore:
            try:
                result = await self._invoke_tool_with_failure_guard(
                    tool, function_name, function_args, tool_call_id=tool_call_id,
                )
                return (idx, tool_call_id, tool, function_name, function_args, result, None)
            except Exception as e:
                logger.exception(f"Error executing tool [{function_name}] in parallel: {e}")
                return (idx, tool_call_id, tool, function_name, function_args, None, str(e))

    async def _execute_tool_entries(
            self,
            parallel_entries: List[Tuple[Any, ...]],
            serial_entries: List[Tuple[Any, ...]],
    ) -> Tuple[List[Tuple[Any, ...]], List[Tuple[Any, ...]]]:
        """按并发上限执行并行条目，再按顺序执行串行条目"""
        semaphore = asyncio.Semaphore(self._max_concurrency)

        parallel_results = await asyncio.gather(
            *[self._run_tool_entry(e, semaphore) for e in parallel_entries],
        ) if parallel_entries else []

        serial_results = []
        for entry in serial_entries:
            tool_call_id, tool, function_name, function_args, idx = entry
            try:
                result = await self._invoke_tool_with_failure_guard(
                    tool, function_name, function_args, tool_call_id=tool_call_id,
                )
                serial_results.append((idx, tool_call_id, tool, function_name, function_args, result, None))
            except Exception as e:
                logger.exception(f"Error executing tool [{function_name}] serially: {e}")
                serial_results.append((idx, tool_call_id, tool, function_name, function_args, None, str(e)))
        return parallel_results, serial_results

    async def _handle_max_iterations(self) -> AsyncGenerator[BaseEvent, None]:
        """迭代超过上限时的强制总结与失败事件"""
        # 14.超过最大迭代次数 - 执行强制总结而非硬错误
        max_iter = self._agent_config.max_iterations
        logger.warning(f"Agent[{self.name}] reached max iterations ({max_iter}), performing forced summary")
        try:
            summary_message = await self._invoke_llm([{
                "role": "user",
                "content": "【系统强制指令】你已达到最大迭代次数限制。必须立即停止调用任何工具，基于已收集的信息给出尽可能完整的最终结果。直接输出结果，不要再调用工具。",
            }])
            if summary_message and summary_message.get("content"):
                # 强制总结也走流式切片,统一前后端交互契约
                # JSON 模式(_format="json_object")的 content 是 JSON,不切片
                async for evt in self._stream_final_answer(
                        strip_dsml_artifacts(summary_message["content"]),
                        content_is_json=(self._format == "json_object"),
                ):
                    yield evt
                return
        except Exception as e:
            logger.error(f"Agent[{self.name}] forced summary failed: {str(e)}")

        yield ErrorEvent(error=f"Agent迭代超过最大迭代次数: {max_iter}, 任务处理失败")

    async def _emit_final_answer(self, message: Optional[Dict[str, Any]]) -> AsyncGenerator[BaseEvent, None]:
        """发射最终答案流式切片或有效回复缺失错误"""
        # 16.在指定步骤内完成了迭代则返回最终答案消息事件
        # 最终答案走流式切片推送,前端先接收 is_streaming 增量,最后接收 is_final 完整内容写库
        # JSON 模式(_format="json_object")的 content 是 LLM 原始 JSON 输出,不切片
        if message and message.get("content") is not None:
            async for evt in self._stream_final_answer(
                    strip_dsml_artifacts(message["content"]),
                    content_is_json=(self._format == "json_object"),
            ):
                yield evt
        else:
            yield ErrorEvent(error="Agent未能生成有效回复内容")
