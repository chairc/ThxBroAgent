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

"""MCPTool 重复轮询提示、异步轮询回退与沙箱附件上传 Mixin。

承载 MCPTool 的退避提示、连续失败重试引导、同步超时自动转异步、
后台轮询与挂起处理、沙箱路径解析与上传；不改变工具 schema 与调用契约。
"""
import asyncio
import json
import logging
import os
import uuid
from typing import (
    Any,
    Dict,
    Optional,
    TYPE_CHECKING,
)
from urllib.parse import urlparse

import httpx

from app.domain.agents.language import active_language, pick_localized
from app.domain.agents.models.tool_result import ToolResult
from app.domain.agents.tools.mcp_runtime.helpers import (
    _MCP_POLL_BACKOFF_SECONDS,
    _MCP_POLL_MAX_ATTEMPTS,
    _PARAM_BACKOFF_THRESHOLD,
    _TOOL_BACKOFF_THRESHOLD,
    _append_hint_to_result,
    _build_backoff_hint,
    _contains_pending_state,
    _extract_result_text,
    _is_query_tool,
    _server_tool_prefix,
)
from app.domain.ports.sandbox.contract import is_sandbox_path

if TYPE_CHECKING:
    from app.domain.ports.task.async_handle_registry import IAsyncHandleRegistry


logger = logging.getLogger(__name__)


class MCPToolAsyncMixin:
    """MCPTool 提示、异步回退与沙箱上传职责"""

    def _detect_and_hint_repeated_query(
        self, tool_name: str, args: Dict[str, Any], result: ToolResult
    ) -> None:
        """检测查询类MCP工具的重复轮询,在结果中追加递增退避提示

        四重感知机制(根因会话72d71cc6/5c8d9c88/d71e315f):
        1. 工具类型感知: 仅查询类工具(list/query/status/task等)生效,
           排除导出/创建类工具(含export/create等),避免误判含get前缀的导出类工具
        2. 结果内容感知: 仅当返回结果含"处理中/pending/processing"等未完成状态词时
           才追加退避提示,任务已完成时不追加(避免"狼来了"效应降低提示信任度)
        3. 参数级感知: 工具名+参数序列化作为key,相同key的连续调用计数,
           达3次触发退避提示(精确相同查询的重复检测)
        4. 工具级感知: 同一查询类工具的pending结果累计计数(不论参数),
           达4次触发退避提示(参数切换轮询检测)
           根因会话d71e315f: LLM交替查询status=0/status=1规避参数级检测

        计数器重置策略:
        - 参数级: 不同参数或非pending结果立即重置
        - 工具级: 工具切换时重置;非pending结果时不立即重置,
          需连续2次非pending才认为任务完成并重置(避免查status=1误重置)

        递增退避: 第3次起提示,建议等待时间递增(60s→120s→180s),
        第5次起强制建议停止轮询并基于已有数据推进任务。

        Args:
            tool_name: MCP工具名称
            args: 调用参数(用于参数感知的重复检测)
            result: 工具调用结果(会被原地修改,追加退避提示)
        """
        # 1.工具类型感知: 仅查询类工具的 pending 状态检测生效
        if not _is_query_tool(tool_name):
            # 批次 29 修复: 非查询类工具(导出/生成类)的连续失败也需检测,
            # 避免同步重试陷入循环(会话1 getWarehousingDetailExport 重复调用 32 次无任何提示)。
            # 仅对失败结果计数,成功结果重置计数。
            self._maybe_hint_failed_retry(tool_name, args, result)
            return
        if not result.success or not result.data:
            return

        # 工具切换时重置工具级计数(不同工具的轮询独立计数)
        if tool_name != self._last_poll_tool:
            self._last_poll_tool = tool_name
            self._tool_pending_count = 0
            self._consecutive_non_pending = 0

        # 2.结果内容感知
        result_text = _extract_result_text(result.data)
        is_pending = _contains_pending_state(result_text)

        # 3.参数级key构建
        args_key = json.dumps(args, sort_keys=True, ensure_ascii=False, default=str)
        query_key = f"{tool_name}:{args_key}"

        if is_pending:
            # pending结果:重置连续非pending计数,累计工具级计数
            self._consecutive_non_pending = 0
            self._tool_pending_count += 1

            # 参数级计数:相同key连续调用才累计
            if query_key == self._last_query_key:
                self._query_call_count += 1
            else:
                self._last_query_key = query_key
                self._query_call_count = 1

            # 4.退避提示触发:参数级3次或工具级4次,取较大值
            if self._query_call_count >= _PARAM_BACKOFF_THRESHOLD:
                hint = _build_backoff_hint(self._query_call_count, tool_name)
                result.data = _append_hint_to_result(result.data, hint)
                # 批次 26: 记录参数级退避触发统计
                if self._poll_stats:
                    self._poll_stats.record_backoff_trigger(tool_name, "param")
                logger.info(
                    f"MCP_POLL_STATS: session={self._session_id} tool={tool_name} "
                    f"level=param call_count={self._query_call_count}"
                )
            elif self._tool_pending_count >= _TOOL_BACKOFF_THRESHOLD:
                hint = _build_backoff_hint(
                    self._tool_pending_count, tool_name, is_tool_level=True
                )
                result.data = _append_hint_to_result(result.data, hint)
                # 批次 26: 记录工具级退避触发统计
                if self._poll_stats:
                    self._poll_stats.record_backoff_trigger(tool_name, "tool")
                logger.info(
                    f"MCP_POLL_STATS: session={self._session_id} tool={tool_name} "
                    f"level=tool call_count={self._tool_pending_count}"
                )
        else:
            # 非pending结果:重置参数级计数
            self._last_query_key = None
            self._query_call_count = 0
            # 工具级计数:连续2次非pending才重置(避免查status=1误重置)
            self._consecutive_non_pending += 1
            if self._consecutive_non_pending >= 2:
                self._tool_pending_count = 0
                self._consecutive_non_pending = 0

    def _maybe_hint_failed_retry(
        self, tool_name: str, args: Dict[str, Any], result: ToolResult
    ) -> None:
        """对非查询类工具(导出/生成类)的连续失败调用注入 task_wait 异步回退引导

        批次 29 新增: 原代码对导出/生成类工具完全跳过退避检测,
        导致 getWarehousingDetailExport 同步重试 32 次无任何系统提示,LLM 陷入循环。

        策略:
        - 成功结果: 重置计数,不提示
        - 失败结果: 累计计数,第3次起注入 task_wait 异步回退引导
        - 参数变化: 重置计数(不同参数是不同业务调用)

        Args:
            tool_name: MCP工具名称
            args: 调用参数(用于参数感知的重复检测)
            result: 工具调用结果(会被原地修改,追加引导提示)
        """
        # 成功结果: 重置计数,不提示
        if result.success:
            self._non_query_fail_count = 0
            self._last_fail_key = None
            return

        # 参数级 key 构建: 相同工具+相同参数才累计(不同参数是不同业务调用)
        args_key = json.dumps(args, sort_keys=True, ensure_ascii=False, default=str)
        fail_key = f"{tool_name}:{args_key}"

        if fail_key != self._last_fail_key:
            # 参数变化,重置计数
            self._last_fail_key = fail_key
            self._non_query_fail_count = 1
        else:
            self._non_query_fail_count += 1

        # 第3次起注入异步重试引导
        if self._non_query_fail_count >= 3:
            hint = pick_localized(
                f"\n\n[系统提示] 工具[{tool_name}]已连续失败"
                f"{self._non_query_fail_count}次。同步超时后系统会自动转异步并返回task_id,"
                f"请用 task_wait(task_id) 等待完成,避免同步重试循环。",
                f"\n\n[System hint] Tool [{tool_name}] has failed "
                f"{self._non_query_fail_count} consecutive times. After a sync timeout the system "
                f"automatically switches to async and returns a task_id; use task_wait(task_id) to "
                f"wait, avoiding a synchronous retry loop.",
                active_language(),
            )
            result.message = (result.message or "") + hint
            if self._poll_stats:
                self._poll_stats.record_backoff_trigger(tool_name, "non_query_retry")
            logger.info(
                f"MCP_POLL_STATS: session={self._session_id} tool={tool_name} "
                f"level=non_query_retry fail_count={self._non_query_fail_count}"
            )

    def _record_invoke_stats(self, tool_name: str, result: ToolResult) -> None:
        """记录 MCP 工具调用统计(批次 26)

        根据 result.data 内容判断是否为 pending 状态,记录到 PollStatsCollector。
        仅当 session_id 已注入(即 _poll_stats 非 None)时生效。

        Args:
            tool_name: MCP 工具名
            result: 工具调用结果
        """
        if not self._poll_stats:
            return
        result_text = _extract_result_text(result.data)
        is_pending = _contains_pending_state(result_text)
        self._poll_stats.record_invoke(tool_name, is_pending)

    async def _auto_fallback_to_async(
        self, tool_name: str, arguments: Dict[str, Any]
    ) -> Optional[ToolResult]:
        """同步超时自动转异步(批次45 )

        同步调用超时后,代码层直接启动后台轮询任务,返回 task_id + task_wait 引导,
        不依赖 LLM follow hint 文本(批次44验证 LLM 不主动使用 async_mode)。

        复用 _run_mcp_async_polling 后台轮询逻辑(与同步超时自动转异步路径一致)。

        Args:
            tool_name: MCP工具名(已解析后的 original_tool_name)
            arguments: 工具参数

        Returns:
            含 task_id 的成功 ToolResult; 无 callback_manager 或异常时返回 None,
            调用方降级为原超时引导(向后兼容)
        """
        if not self._callback_manager:
            logger.info(f"Skipped auto async fallback: no callback_manager, tool={tool_name}")
            return None
        try:
            mcp_task_id = f"mcp_{uuid.uuid4().hex[:12]}"
            await self._callback_manager.register(mcp_task_id)
            # E3白名单扩展: 注册表+回流通知器同注入时登记句柄绑定(MCP后台轮询
            # 为进程内完成路径,挂起会话由通知器唤醒;缺失任一不绑定,保持阻塞等待)
            async_registry = getattr(self, "_async_registry", None)
            completion_notifier = getattr(self, "_async_completion_notifier", None)
            if async_registry is not None and completion_notifier is not None and self._session_id:
                from app.core.metrics import observe_async_tool
                if await async_registry.bind(mcp_task_id, self._session_id):
                    observe_async_tool("bound")
            background_task = asyncio.create_task(
                self._run_mcp_async_polling(
                    task_id=mcp_task_id, target_name=tool_name, target_args=arguments,
                ),
                name=f"mcp_async_{mcp_task_id}",
            )
            self._background_tasks[mcp_task_id] = background_task
            if self._poll_stats:
                self._poll_stats.record_async_task(tool_name)
            logger.info(
                f"MCP_POLL_STATS: session={self._session_id} tool={tool_name} "
                f"event=auto_async_fallback task_id={mcp_task_id}"
            )
            return ToolResult(
                success=True,
                message=pick_localized(
                    f"调用MCP工具[{tool_name}]同步超时,已自动转为异步任务(task_id={mcp_task_id})。"
                    f"请调用 task_wait(task_id='{mcp_task_id}') 等待完成并获取结果。",
                    f"MCP tool [{tool_name}] timed out synchronously and was converted to an async "
                    f"task (task_id={mcp_task_id}). Call task_wait(task_id='{mcp_task_id}') to wait "
                    f"for completion and get the result.",
                    active_language(),
                ),
                data={
                    "task_id": mcp_task_id,
                    "status": "running",
                    "tool_name": tool_name,
                    "auto_async": True,
                },
            )
        except Exception as e:
            logger.warning(f"Auto async fallback failed, reverting to original timeout guidance: tool={tool_name}, error={e}")
            return None

    async def _run_mcp_async_polling(
        self,
        task_id: str,
        target_name: str,
        target_args: Dict[str, Any],
    ) -> None:
        """后台轮询 MCP 异步任务,完成时通知 task_wait()

        策略:
        1. 立即调用MCP工具获取初始结果
        2. 若含 pending 状态,按递增退避(60/120/180s)再次调用相同参数查询
        3. 当返回非 pending 状态时,任务完成,notify task_wait
        4. 超过 _MCP_POLL_MAX_ATTEMPTS 次仍 pending,notify 失败状态

        异常隔离: 任何异常都不会抛出,统一转为失败 payload 通知等待方
        """
        payload: Dict[str, Any]
        try:
            attempt = 0
            result = await self._invoke_backend(target_name, target_args)
            result_text = _extract_result_text(result.data)
            is_pending = _contains_pending_state(result_text)

            while is_pending and attempt < _MCP_POLL_MAX_ATTEMPTS:
                wait_seconds = _MCP_POLL_BACKOFF_SECONDS[
                    min(attempt, len(_MCP_POLL_BACKOFF_SECONDS) - 1)
                ]
                logger.info(
                    f"MCP async task polling: task_id={task_id}, "
                    f"attempt={attempt + 1}/{_MCP_POLL_MAX_ATTEMPTS}, "
                    f"wait={wait_seconds}s, tool={target_name}"
                )
                await asyncio.sleep(wait_seconds)
                attempt += 1
                result = await self._invoke_backend(target_name, target_args)
                result_text = _extract_result_text(result.data)
                is_pending = _contains_pending_state(result_text)

            if is_pending:
                logger.warning(
                    f"MCP async task timed out: task_id={task_id}, tool={target_name}, "
                    f"still processing after {_MCP_POLL_MAX_ATTEMPTS} polls"
                )
                payload = {
                    "success": False,
                    "message": (
                        f"MCP 异步任务[{target_name}]已轮询"
                        f"{_MCP_POLL_MAX_ATTEMPTS}次仍处理中,"
                        f"建议向用户报告进度或基于已有数据推进任务。"
                    ),
                    "data": result.data,
                }
            else:
                logger.info(
                    f"MCP async task completed: task_id={task_id}, tool={target_name}"
                )
                payload = {
                    "success": result.success,
                    "message": result.message or "",
                    "data": result.data,
                }
        except asyncio.CancelledError:
            logger.info(f"MCP async task cancelled: task_id={task_id}")
            payload = {"success": False, "message": "任务已取消", "data": None}
            raise
        except Exception as e:
            logger.exception(
                f"MCP async task raised an error: task_id={task_id}, tool={target_name}, error={e}"
            )
            payload = {
                "success": False,
                "message": f"MCP 异步任务异常: {str(e)}",
                "data": None,
            }
        finally:
            try:
                await self._callback_manager.notify(task_id, payload)
            except Exception as notify_err:
                logger.error(
                    f"Failed to notify MCP async task: task_id={task_id}, error={notify_err}"
                )
            # E3白名单扩展: 进程内完成回流(挂起会话由此通知器驱动唤醒,
            # 未注入/异常均不影响notify已完成的事实)
            completion_notifier = getattr(self, "_async_completion_notifier", None)
            if completion_notifier is not None:
                try:
                    await completion_notifier(task_id, payload)
                except Exception as wake_err:
                    logger.warning(
                        f"Failed to schedule MCP async task wake-up: task_id={task_id}, error={wake_err}"
                    )
            self._background_tasks.pop(task_id, None)

    def cancel_background_tasks(self) -> None:
        """取消所有后台异步任务(会话停止时调用,)

        同步操作,不等待任务完成。已取消的任务会通过 _run_mcp_async_polling
        的 finally 块通知等待方(若存在)。
        """
        if not self._background_tasks:
            return
        for task_id, task in list(self._background_tasks.items()):
            if not task.done():
                task.cancel()
                logger.info(f"Cancelled MCP async task: task_id={task_id}")
        self._background_tasks.clear()

    async def _resolve_sandbox_paths(
        self, tool_name: str, arguments: Dict[str, Any]
    ) -> Dict[str, Any]:
        """检测并解析参数中的沙箱路径，自动上传文件到MCP服务

        当MCP工具参数包含沙箱路径时，MCP服务无法直接访问。
        此方法自动将沙箱文件上传到对应MCP服务的/upload端点，
        并将参数中的沙箱路径替换为upload://引用，对调用方透明。
        """
        if not self._sandbox or not self._mcp_config:
            return arguments

        resolved = dict(arguments)
        for key, value in resolved.items():
            if not is_sandbox_path(value):
                continue

            upload_url = self._get_upload_url(tool_name)
            if not upload_url:
                logger.warning(f"Cannot determine upload endpoint for MCP tool [{tool_name}], skipping sandbox path resolution")
                continue

            try:
                upload_ref = await self._upload_sandbox_file(value, upload_url)
                if upload_ref:
                    logger.info(f"Sandbox file auto-uploaded: {value} -> {upload_ref}")
                    resolved[key] = upload_ref
            except Exception as e:
                logger.error(f"Sandbox file upload failed [{value}]: {e}")

        return resolved

    def _get_upload_url(self, tool_name: str) -> Optional[str]:
        """根据工具名推导对应MCP服务的上传端点URL"""
        if not self._mcp_config:
            return None

        for server_name, server_config in self._mcp_config.mcpServers.items():
            # 规范化前缀与生成侧一致(中文服务名slug化)
            expected_prefix = _server_tool_prefix(server_name)
            if tool_name.startswith(f"{expected_prefix}_") and server_config.url:
                parsed = urlparse(server_config.url)
                return f"{parsed.scheme}://{parsed.netloc}/upload"

        return None

    async def _upload_sandbox_file(self, sandbox_path: str, upload_url: str) -> Optional[str]:
        """从沙箱下载文件并上传到MCP服务，返回upload://引用"""
        file_data = await self._sandbox.download_file(sandbox_path)
        if not file_data:
            raise RuntimeError(f"沙箱文件下载失败: {sandbox_path}")

        filename = os.path.basename(sandbox_path)
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(
                upload_url,
                files={"file": (filename, file_data)},
            )
            resp.raise_for_status()
            data = resp.json()

        upload_ref = data.get("upload_ref")
        if not upload_ref:
            raise RuntimeError(f"上传响应缺少upload_ref: {data}")
        return upload_ref
