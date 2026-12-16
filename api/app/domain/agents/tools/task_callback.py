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

"""异步任务回调通知工具()

提供 task_wait 工具,LLM 调用此工具等待异步任务完成,
替代反复 sleep + read_output 轮询,节省 token。

使用场景:
1. LLM 调用 shell_execute(async_mode=True) 启动长耗时命令 → 立即返回 task_id
2. LLM 调用 task_wait(task_id, timeout=240) 阻塞等待命令完成
3. 命令完成时通过 TaskCallbackManager 通知 task_wait 返回结果

注意:
- task_wait 工具依赖 TaskCallbackManager 实例,未注入时返回错误引导 LLM 改用其他方式
- 工具自动清理回调资源(等待完成后 cancel)
- 等待期间周期性发布进度心跳(方案C): 重置任务无事件超时计时器,
  防止长命令(大文件下载等)零事件等待被 300s 硬超时误杀(生产实锤案例)
"""
import asyncio
import logging
import time
from typing import Awaitable, Callable, Optional, TYPE_CHECKING

from app.domain.ports.task.callback import TaskCallbackManager
from app.domain.agents.language import active_language, pick_localized
from app.domain.agents.models.tool_result import ToolResult
from app.domain.agents.tools.async_handle import build_suspend_tool_result
from app.domain.agents.tools.base import BaseTool, tool

if TYPE_CHECKING:
    from app.domain.ports.task.async_handle_registry import IAsyncHandleRegistry

logger = logging.getLogger(__name__)

# task_wait 默认超时(秒): 240s 留 60s 余量,单轮零事件等待不跨 300s 硬超时线
_DEFAULT_WAIT_TIMEOUT = 240
# task_wait 最大超时(秒),超过则截断: 与 TASK_NO_EVENT_TIMEOUT(300s) 自洽,
# 即使心跳发布失效,单轮等待也必然先于硬超时返回(生产实锤: LLM曾传420s被硬超时风险暴露)
_MAX_WAIT_TIMEOUT = 240
# 等待期间心跳间隔(秒): 周期性发布进度事件重置无事件超时计时器(方案C)
_WAIT_HEARTBEAT_SECONDS = 30


class TaskCallbackTool(BaseTool):
    """异步任务回调通知工具箱()

    提供 task_wait 工具,让 LLM 在等待异步任务完成时通过回调通知机制阻塞等待,
    避免反复调用 shell_wait_process + sleep 轮询浪费 token。
    """
    name: str = "task_callback"

    def __init__(
            self,
            callback_manager: Optional[TaskCallbackManager] = None,
            progress_notifier: Optional[Callable[[str], Awaitable[None]]] = None,
            async_handle_registry: Optional["IAsyncHandleRegistry"] = None,
    ) -> None:
        """构造函数

        Args:
            callback_manager: 异步任务回调管理器实例
                - 已注入: 支持 task_wait 等待异步任务完成
                - None: task_wait 返回错误,引导 LLM 改用 shell_wait_process
                (向后兼容:旧调用方未注入时不破坏现有流程)
            progress_notifier: 长等待进度发布器(可选,异步回调,入参为进度文案)
                - 已注入: task_wait 阻塞等待期间周期性发布进度心跳,重置任务
                  无事件超时计时器,防止长命令(大文件下载等)被 300s 硬超时误杀
                - None: 不发布心跳(向后兼容)
            async_handle_registry: E3异步句柄注册表(可选,async_tool_enabled
                开启且句柄已绑定会话时注入)——注入后 task_wait 对未完成任务
                返回挂起标记(会话转ASYNC_WAITING,完成回流自动唤醒),消除
                阻塞等待;None时保持既有阻塞等待语义(向后兼容)
        """
        super().__init__()
        self._callback_manager = callback_manager
        self._progress_notifier = progress_notifier
        self._async_registry = async_handle_registry

    async def _try_async_suspend(self, task_id: str) -> Optional[ToolResult]:
        """E3挂起判定: 句柄已绑定时"秒回或挂起",否则返回None走阻塞等待

        - peek命中(任务已完成): 消费式秒回结果(对齐wait快路径语义,清理回调流
          与绑定),会话不挂起继续执行;
        - peek未完成: 返回挂起标记结果,由ReActAgent.execute_step转ASYNC_WAITING;
        - 句柄未绑定(绑定失败/asyncio降级模式/MCP异步任务): 返回None,
          调用方走既有阻塞等待(回流唤醒对该类句柄不可达,挂起会导致会话卡死)。
        """
        from app.core.metrics import observe_async_tool

        try:
            bound = await self._async_registry.exists(task_id)
        except Exception as e:
            logger.warning(f"E3 suspend eligibility check raised an error (fallback to blocking wait): task_id={task_id}, error={e}")
            return None
        if not bound:
            return None

        try:
            payload = await self._callback_manager.peek(task_id)
        except Exception as e:
            logger.warning(f"E3 pre-suspend peek raised an error (suspend as unfinished): task_id={task_id}, error={e}")
            payload = None

        if payload is not None:
            # 快路径: 任务已完成,消费式秒回(不再挂起,也无需回流唤醒)
            observe_async_tool("fastpath")
            try:
                await self._callback_manager.cancel(task_id)  # 对齐wait消费语义清理回调流
                await self._async_registry.drop(task_id)
            except Exception as e:
                logger.warning(f"E3 fast-path cleanup failed (does not block result return): task_id={task_id}, error={e}")
            logger.info(f"task_wait E3 fast-path immediate return: task_id={task_id}")
            return ToolResult(
                success=payload.get("success", True),
                message=payload.get("message", ""),
                data=payload.get("data"),
            )

        # 未完成: 挂起会话,完成事件回流后由SessionWakeService自动唤醒
        observe_async_tool("suspend")
        logger.info(f"task_wait E3 suspend: task_id={task_id}, session moved to ASYNC_WAITING")
        return build_suspend_tool_result(task_id)

    def set_progress_notifier(
            self, publisher: Optional[Callable[[str], Awaitable[None]]]
    ) -> None:
        """绑定长等待进度发布器

        Args:
            publisher: 接收进度文案的异步回调
        """
        self._progress_notifier = publisher

    async def _publish_wait_heartbeat(self, task_id: str, elapsed_seconds: int) -> None:
        """发布 task_wait 等待进度心跳(方案C,全容错)

        心跳经上层注入的发布器写入任务输出流(is_streaming=True,仅推SSE不写DB):
        SSE消费侧重置无事件超时计时器,前端isHeartbeatMessage自动过滤不污染对话。
        任意环节失败(发布器未注入/Redis不可达)仅记日志,绝不阻断等待主流程。
        """
        if self._progress_notifier is None:
            return
        try:
            await self._progress_notifier(pick_localized(
                f"异步任务[{task_id}]仍在执行中(已等待{elapsed_seconds}秒),请稍候...",
                f"Async task [{task_id}] is still running ({elapsed_seconds}s elapsed), please wait...",
                active_language(),
            ))
        except Exception as e:
            logger.warning(
                f"task_wait heartbeat publish failed (does not block waiting): task_id={task_id}, error={e}"
            )

    async def _wait_with_heartbeat(self, task_id: str, timeout_seconds: int):
        """阻塞等待任务回调,期间周期性发布进度心跳(方案C)

        以分片 await 方式等待 callback_manager.wait 完成,每达到
        _WAIT_HEARTBEAT_SECONDS 间隔发布一次心跳;wait 抛出的异常原样
        向上传导(与直接 await 语义一致)。

        Returns:
            callback_manager.wait 的返回值(完成事件 payload,超时为 None)

        Raises:
            wait 协程的任意异常(由调用方统一处理)
        """
        wait_task = asyncio.ensure_future(
            self._callback_manager.wait(task_id, timeout_seconds)
        )
        started_at = time.monotonic()
        last_heartbeat_at = started_at
        try:
            while not wait_task.done():
                await asyncio.wait({wait_task}, timeout=_WAIT_HEARTBEAT_SECONDS)
                now = time.monotonic()
                if not wait_task.done() and now - last_heartbeat_at >= _WAIT_HEARTBEAT_SECONDS:
                    last_heartbeat_at = now
                    await self._publish_wait_heartbeat(task_id, int(now - started_at))
            return wait_task.result()
        except asyncio.CancelledError:
            # 工具被取消(会话停止等): 取消底层等待协程,避免协程泄漏
            wait_task.cancel()
            raise

    @tool(
        name="task_wait",
        description=(
            "等待异步任务完成并返回结果。用于 shell_execute(async_mode=true) "
            "启动的后台命令、MCP 工具(mcp_* async_mode=true) 启动的 MCP 异步任务等场景。"
            "调用此工具后会阻塞直到任务完成或超时,期间不消耗 LLM token。"
            "默认超时240秒,最大240秒。"
        ),
        parameters={
            "task_id": {
                "type": "string",
                "description": (
                    "异步任务的唯一标识符(由 shell_execute async_mode=true 或 "
                    "MCP 工具 mcp_* async_mode=true 等异步工具返回,形如 'shell_xxx' 或 'mcp_xxx')"
                ),
            },
            "timeout": {
                "type": "integer",
                "description": (
                    "(可选)等待超时时间(秒),默认240,最大240。"
                    "超时后返回未完成状态,可继续调用 task_wait 等待。"
                ),
            },
        },
        required=["task_id"],
    )
    async def task_wait(
            self,
            task_id: str,
            timeout: Optional[int] = None,
    ) -> ToolResult:
        """等待异步任务完成

        Args:
            task_id: 任务标识
            timeout: 等待超时秒数

        Returns:
            ToolResult: 任务结果或超时信息
        """
        if not self._callback_manager:
            logger.warning("task_wait call failed: TaskCallbackManager not injected")
            return ToolResult(
                success=False,
                message=pick_localized(
                    "异步任务回调未启用,请改用 shell_wait_process 或 shell_read_output "
                    "轮询等待命令完成。",
                    "Async task callbacks are disabled; use shell_wait_process or "
                    "shell_read_output to poll for command completion instead.",
                    active_language(),
                ),
            )

        if not task_id:
            return ToolResult(success=False, message=pick_localized(
                "task_id 不能为空", "task_id cannot be empty", active_language(),
            ))

        # 次生发现#1修复: 先判存在再等待,区分"执行中超时"与"从未注册"
        # (LLM 编造 task_id / 会话重启丢失 / 任务已被消费),避免误导死等
        try:
            registered = await self._callback_manager.is_registered(task_id)
        except Exception as e:
            logger.warning(f"task_wait failed to query task registration status (continuing to wait): task_id={task_id}, error={e}")
            registered = True
        if not registered:
            logger.info(f"task_wait fast failure: task does not exist, task_id={task_id}")
            return ToolResult(
                success=False,
                message=pick_localized(
                    f"任务[{task_id}]不存在(从未启动、已完成并被读取、或已过期清理)。"
                    f"请勿继续等待此task_id:检查拼写是否与启动时返回的一致;"
                    f"若任务确需执行,请用 async_mode=true 重新启动后再 task_wait;"
                    f"若仅需查看结果,可直接进行后续步骤。",
                    f"Task [{task_id}] does not exist (never started, already consumed, or expired). "
                    f"Do not keep waiting for this task_id: check that it matches the one returned at "
                    f"startup. If the task must run, restart it with async_mode=true and then call "
                    f"task_wait; if you only need the result, continue with the next steps.",
                    active_language(),
                ),
                data={"task_id": task_id, "status": "not_found"},
            )

        # 截断超时到最大值,防止 LLM 设置过长导致会话卡死:
        # 240s上限与TASK_NO_EVENT_TIMEOUT(300s)自洽,单轮等待必先于硬超时返回
        effective_timeout = _DEFAULT_WAIT_TIMEOUT if timeout is None else timeout
        if effective_timeout <= 0:
            effective_timeout = _DEFAULT_WAIT_TIMEOUT
        effective_timeout = min(effective_timeout, _MAX_WAIT_TIMEOUT)

        # E3异步工具事件化: 注册表已注入且句柄已绑定会话时,走"秒回/挂起"分支
        # (已完成→非消费式peek秒回;未完成→返回挂起标记,会话转ASYNC_WAITING,
        # 沙箱回调回流后自动唤醒续接);未绑定句柄(绑定失败/asyncio降级/MCP异步)
        # 与注册表未注入(开关关闭)保持既有阻塞等待语义
        if self._async_registry is not None:
            suspend_result = await self._try_async_suspend(task_id)
            if suspend_result is not None:
                return suspend_result

        logger.info(f"task_wait started waiting: task_id={task_id}, timeout={effective_timeout}s")
        try:
            payload = await self._wait_with_heartbeat(task_id, effective_timeout)
        except Exception as e:
            logger.exception(f"task_wait wait raised an error: task_id={task_id}, error={e}")
            return ToolResult(
                success=False,
                message=pick_localized(
                    f"等待异步任务异常: {str(e)}",
                    f"Error while waiting for the async task: {str(e)}",
                    active_language(),
                ),
            )

        if payload is None:
            logger.info(f"task_wait timed out: task_id={task_id}, timeout={effective_timeout}s")
            return ToolResult(
                success=True,
                message=pick_localized(
                    f"任务[{task_id}]等待超时({effective_timeout}秒),任务仍在后台执行中(非失败)。"
                    f"请再次调用 task_wait(task_id=\"{task_id}\", timeout=240) 继续等待。"
                    f"严禁重新执行相同命令或重写当前步骤:重复启动会造成多份相同任务并行,"
                    f"重复消耗资源且结果互相覆盖;任务不会因等待超时而丢失。"
                    f"如需检查进度,用同步 shell_execute 执行轻量检查命令"
                    f"(如 ls -la 查看产物文件大小是否变化),严禁重跑原命令;"
                    f"确认任务僵死(多轮超时且产物无进展)时,用 task_cancel(task_id=\"{task_id}\") "
                    f"放弃该任务并更换方案,严禁无限干等。"
                    f"大文件下载/批量解析等场景需多轮 task_wait。",
                    f"Task [{task_id}] timed out after {effective_timeout}s but is still running in "
                    f"the background (not a failure). Call task_wait(task_id=\"{task_id}\", timeout=240) "
                    f"again to keep waiting. Do not re-run the same command or rewrite this step: "
                    f"duplicate launches run the same task in parallel, waste resources, and overwrite "
                    f"each other's results; the task is not lost on wait timeout. To check progress, run "
                    f"a lightweight command with synchronous shell_execute (e.g. ls -la to see whether "
                    f"output file sizes change); never re-run the original command. If the task is stuck "
                    f"(multiple timeouts with no artifact progress), call task_cancel(task_id=\"{task_id}\") "
                    f"to abandon it and switch approach instead of waiting forever. Large downloads or "
                    f"batch parsing may need several task_wait rounds.",
                    active_language(),
                ),
                data={"task_id": task_id, "status": "timeout"},
            )

        # 任务完成,返回 payload
        logger.info(
            f"task_wait completed: task_id={task_id}, success={payload.get('success')}"
        )
        return ToolResult(
            success=payload.get("success", True),
            message=payload.get("message", ""),
            data=payload.get("data"),
        )
