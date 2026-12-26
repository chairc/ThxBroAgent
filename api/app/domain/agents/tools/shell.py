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

"""沙箱 Shell 工具。

在会话沙箱中执行命令、读取控制台输出并支持异步任务。
"""
import asyncio
import logging
import re
import time
import uuid
from typing import Awaitable, Callable, Optional, TYPE_CHECKING

from app.core.config import get_settings
from app.domain.ports.sandbox.sandbox import Sandbox
from app.domain.ports.sandbox.contract import (
    SANDBOX_WORKDIR,
    TASK_STATUS_DIR,
    TASK_WRAPPER_PATH_TEMPLATE,
)
from app.domain.ports.task.callback import TaskCallbackManager
from app.domain.agents.language import active_language, pick_localized
from app.domain.agents.models.tool_result import ToolResult
from app.domain.agents.tools.base import BaseTool, tool

if TYPE_CHECKING:
    from app.domain.ports.task.async_handle_registry import IAsyncHandleRegistry

logger = logging.getLogger(__name__)

# 异步任务默认超时(秒),与 exec_command 默认 300s 一致
_DEFAULT_ASYNC_TIMEOUT = 300
# 合法 task_id 格式(防注入): 系统生成的任务号形如 {前缀}_{12位hex},
# 如 shell_a1b2c3d4e5f6 / mcp_a1b2c3d4e5f6;task_cancel 拼接沙箱命令前严格校验
_TASK_ID_PATTERN = re.compile(r"^[a-z]+_[0-9a-f]{12}$")
# 同步模式收割轮询: 单轮 wait_process 等待时长(秒)
_SYNC_POLL_SLICE_SECONDS = 60
# 同步模式收割总超时上限(秒),超时后返回当前输出与 running 状态供 LLM 续读
_SYNC_POLL_MAX_SECONDS = 600
# 同步模式收割心跳间隔(秒): 轮询收割期间命令长时间无返回时,周期性发布进度
# 心跳事件重置任务无事件超时计时器(TASK_NO_EVENT_TIMEOUT=300s)。生产实锤:
# 沙箱内pip安装大依赖耗时>10分钟,收割期间零事件导致任务被300s硬超时误杀。
_POLL_HEARTBEAT_SECONDS = 30

# Batch 40 / 方向1: 沙箱回调模式配置（统一从 app.core.config 配置入口读取）
_settings = get_settings()
# API 回调端点 URL(沙箱 → API 方向, Docker 网络内通信)
_API_CALLBACK_URL = _settings.sandbox_callback_url
# 模式开关(True 时优先使用沙箱侧执行+回调,False 时降级到 asyncio.Task 轮询)
_P11_ENABLED = _settings.p11_sandbox_callback_enabled
# P11启动自检延迟(秒): wrapper首行即写初始状态文件,启动后探测其存在性;
# 崩溃(语法/解释器/权限)则文件缺失→判定失败降级asyncio路径。沙箱侧
# python3冷启动+写文件<1s,1.5s余量足够,相对分钟级异步任务开销可忽略
_P11_BOOTSTRAP_PROBE_DELAY_SECONDS = 1.5

# 沙箱内 wrapper 脚本模板(在沙箱内运行实际命令并写入状态文件)
# __TASK_STATUS_DIR__ 占位符由 _try_p11_mode 写入前替换为契约值(sandbox_contract)
_P11_WRAPPER_TEMPLATE = '''#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""沙箱回调 wrapper(Batch 40 / 方向1, 由 API 自动生成)"""
import json, os, subprocess, sys, time
from pathlib import Path

task_id = sys.argv[1]
exec_dir = sys.argv[2]
command = sys.argv[3]
timeout = int(sys.argv[4]) if len(sys.argv) > 4 else 300
callback_url = sys.argv[5] if len(sys.argv) > 5 else ""

status_dir = Path("__TASK_STATUS_DIR__")
status_dir.mkdir(parents=True, exist_ok=True)
status_file = status_dir / f"{task_id}.json"

# 写入初始状态(含 callback_url, 供 callback_agent 使用)
initial = {"task_id": task_id, "api_callback_url": callback_url, "started_at": time.time()}
status_file.write_text(json.dumps(initial, ensure_ascii=False), encoding="utf-8")

try:
    result = subprocess.run(
        command, shell=True, cwd=exec_dir, capture_output=True,
        text=True, timeout=timeout,
    )
    payload = {
        "task_id": task_id,
        "result": {
            "success": result.returncode == 0,
            "message": result.stdout[-5000:] if result.stdout else "",
            "data": {"stdout": result.stdout, "stderr": result.stderr[-2000:]},
            "exit_code": result.returncode,
        },
    }
except subprocess.TimeoutExpired as e:
    # 超时也要带回已产生的输出:仅回一句"超时"会让 LLM 原样重跑整段命令,
    # 白付一次超时代价。subprocess.run 超时时 e.stdout/e.stderr 已含已读内容。
    partial_stdout = e.stdout or ""
    partial_stderr = e.stderr or ""
    if isinstance(partial_stdout, bytes):
        partial_stdout = partial_stdout.decode("utf-8", "replace")
    if isinstance(partial_stderr, bytes):
        partial_stderr = partial_stderr.decode("utf-8", "replace")
    payload = {
        "task_id": task_id,
        "result": {
            "success": False,
            "message": pick_localized(
                f"命令超时({timeout}s)被终止;以下是终止前已产生的输出"
                f"(stdout {len(partial_stdout)} 字符),可直接复用,不要原样重跑",
                f"The command timed out ({timeout}s) and was terminated; the output produced before "
                f"termination is below (stdout {len(partial_stdout)} chars). Reuse it directly; do "
                f"not re-run the same command.",
                active_language(),
            ),
            "data": {
                "stdout": partial_stdout,
                "stderr": partial_stderr[-2000:],
                "timed_out": True,
            },
            "exit_code": -1,
        },
    }
except Exception as e:
    payload = {
        "task_id": task_id,
        "result": {
            "success": False, "message": str(e),
            "data": None, "exit_code": -1,
        },
    }

# 合并初始状态(保留 api_callback_url)
final = {**initial, **payload}
status_file.write_text(json.dumps(final, ensure_ascii=False), encoding="utf-8")
'''


class ShellTool(BaseTool):
    """Shell工具箱，提供Shell交互相关功能

    异步回调通知:
    - shell_execute 支持 async_mode=true 参数
    - 启用后立即返回 task_id,命令在后台 asyncio Task 中执行
    - 命令完成时通过 TaskCallbackManager.notify 推送结果
    - LLM 调用 task_wait(task_id) 等待完成并获取结果
    """
    name: str = "shell"

    def __init__(
            self,
            sandbox: Sandbox,
            callback_manager: Optional[TaskCallbackManager] = None,
            progress_notifier: Optional[Callable[[str], Awaitable[None]]] = None,
            async_handle_registry: Optional["IAsyncHandleRegistry"] = None,
            agent_session_id: Optional[str] = None,
            async_completion_notifier: Optional[Callable[[str, dict], Awaitable[None]]] = None,
    ) -> None:
        """构造函数，完成Shell工具箱初始化

        Args:
            sandbox: 沙箱实例
            callback_manager: 异步任务回调管理器(可选)
                - 已注入: shell_execute(async_mode=true) 可用
                - None: async_mode=true 时降级为同步执行(向后兼容)
            progress_notifier: 长命令进度发布器(可选,异步回调,入参为进度文案)
                - 已注入: 同步收割轮询期间周期性发布进度心跳,重置任务无事件
                  超时计时器,防止长命令(如沙箱内pip安装)误触发300s硬超时
                - None: 不发布心跳(向后兼容)
            async_handle_registry: E3异步句柄注册表(可选,async_tool_enabled
                开启时注入)——P11与asyncio降级模式异步启动时登记task_id→会话
                绑定,使完成回流可路由回所属会话自动唤醒;None时零行为变化
            agent_session_id: 会话ID(E3绑定登记用,注册表未注入时忽略)
            async_completion_notifier: E3进程内完成回流通知器(可选,asyncio
                降级路径专用——该路径不经沙箱回调端点,完成后由此通知器驱动
                回流唤醒;P11路径由回调端点触发,不依赖本通知器)
        """
        super().__init__()
        self.sandbox = sandbox
        self._callback_manager = callback_manager
        self._progress_notifier = progress_notifier
        self._async_registry = async_handle_registry
        self._agent_session_id = agent_session_id
        self._async_completion_notifier = async_completion_notifier
        # 后台任务追踪表: task_id -> asyncio.Task(用于会话停止时取消)
        self._background_tasks: dict[str, asyncio.Task] = {}
        # 默认Shell会话id(方案B): 同步路径省略session_id时复用,使"命令数≠会话数"。
        # 懒初始化: ShellTool随Flow按消息粒度创建,实例生命周期=单条用户消息,
        # 因此该id天然按消息隔离,沙箱侧无需感知。async路径不复用(避免同步命令
        # 复用会话时终止async后台进程造成互杀)。
        self._default_session_id: Optional[str] = None

    def set_progress_notifier(self, notifier: Callable[[str], Awaitable[None]]) -> None:
        """绑定任务进度发布器

        Args:
            notifier: 接收进度文案的异步回调
        """
        self._progress_notifier = notifier

    @property
    def default_session_id(self) -> Optional[str]:
        """暴露默认会话id供流式轮询覆盖省略场景(只读,未初始化时为None)"""
        return self._default_session_id

    def _get_default_session_id(self) -> str:
        """获取(懒初始化)默认Shell会话id: 同步路径复用锚点"""
        if self._default_session_id is None:
            self._default_session_id = f"shell_msg_{uuid.uuid4().hex[:8]}"
            logger.debug(f"shell_execute initialized message-level default session: {self._default_session_id}")
        return self._default_session_id

    @tool(
        name="shell_execute",
        description=(
            "在指定 Shell 会话中执行命令。可用于运行代码、安装依赖包或文件管理。"
            "命令默认超时300秒，超时后自动终止；可通过timeout参数自定义超时时间（最大600秒）。"
            "支持 async_mode=true 异步执行: 启动后立即返回 task_id,后续通过 task_wait 工具等待完成,"
            "避免长时间阻塞影响其他步骤的规划与执行。"
            "session_id 和 exec_dir 为可选参数,省略时自动创建会话并使用默认工作目录。"
        ),
        parameters={
            "session_id": {
                "type": "string",
                "description": "(可选)目标 Shell 会话的唯一标识符,省略时自动创建新会话",
            },
            "exec_dir": {
                "type": "string",
                "description": f"(可选)执行命令的工作目录(绝对路径),省略时使用默认目录 {SANDBOX_WORKDIR}",
            },
            "command": {
                "type": "string",
                "description": "要执行的 Shell 命令。支持通过 && 或 heredoc 合并多个命令;批量同类操作(如多工作表写入)建议合并为单次调用(在 Python 脚本内用循环完成),减少调用次数节省 token。",
            },
            "timeout": {
                "type": "integer",
                "description": "命令超时时间（秒），超时后自动终止进程。默认300秒，最大600秒。对于已知耗时较长的命令（如编译、下载大文件）可适当增大",
            },
            "async_mode": {
                "type": "boolean",
                "description": (
                    "(可选)是否异步执行,默认false同步阻塞。"
                    "设为true时立即返回task_id,后续调用task_wait工具等待完成。"
                    "适用于长耗时命令(>30秒),让LLM在等待期间可继续规划后续步骤。"
                ),
            },
        },
        required=["command"],
    )
    async def shell_execute(
            self,
            command: str,
            session_id: Optional[str] = None,
            exec_dir: Optional[str] = None,
            timeout: Optional[int] = None,
            async_mode: bool = False,
    ) -> ToolResult:
        """在沙箱中执行 Shell 命令

        Args:
            command: 命令文本
            session_id: 复用的 Shell 会话 ID
            exec_dir: 执行目录
            timeout: 超时秒数
            async_mode: 是否以后台异步模式执行

        Returns:
            ToolResult: 命令输出或异步任务标识
        """
        # 批次41+方案B: session_id 自动填充与消息级复用
        # - 显式传入: 尊重调用方指定(含容量拒绝文案回传的可复用id)
        # - 同步路径省略: 复用消息级默认会话(命令数≠会话数,消除沙箱会话挤兑)
        # - async路径省略: 每次新id(后台进程生命周期独立,复用会遭同步命令终止)
        if not session_id:
            if async_mode or not self._callback_manager:
                session_id = f"shell_{uuid.uuid4().hex[:12]}"
                logger.debug(f"shell_execute no session_id passed, created an independent session: {session_id}")
            else:
                session_id = self._get_default_session_id()
                logger.debug(f"shell_execute no session_id passed, reusing default session: {session_id}")
        if not exec_dir:
            exec_dir = SANDBOX_WORKDIR

        # 同步模式: 保持原行为,向后兼容
        if not async_mode:
            return await self._exec_sync_and_inject_session(session_id, exec_dir, command, timeout)

        # 异步模式: 需要回调管理器,未注入时降级为同步
        if not self._callback_manager:
            logger.info(
                f"shell_execute async_mode=true but TaskCallbackManager not injected, "
                f"falling back to synchronous execution: session_id={session_id}, command={command[:50]}"
            )
            return await self._exec_sync_and_inject_session(session_id, exec_dir, command, timeout)

        # 生成 task_id 并注册
        task_id = f"shell_{uuid.uuid4().hex[:12]}"
        await self._callback_manager.register(task_id)
        effective_timeout = timeout if timeout is not None else _DEFAULT_ASYNC_TIMEOUT

        # Batch 40 / 方向1: 沙箱回调模式(优先,命令在沙箱侧独立执行)
        # 降级: 失败时回退到 asyncio.Task 模式(向后兼容)
        if _P11_ENABLED:
            p11_success = await self._try_p11_mode(
                task_id, session_id, exec_dir, command, effective_timeout
            )
            if p11_success:
                logger.info(
                    f"shell_execute P11 async task started: task_id={task_id}, "
                    f"session_id={session_id}, command={command[:50]}"
                )
                # E3异步工具事件化: 登记task_id→会话绑定,使沙箱完成回调可跨副本
                # 路由回所属会话自动唤醒(回调端点经GETDEL原子认领,幂等)
                await self._bind_async_handle(task_id)
                return ToolResult(
                    success=True,
                    message=pick_localized(
                        f"命令已异步启动(沙箱回调模式),task_id={task_id}。"
                        f"请调用 task_wait 工具等待完成并获取结果(task_id 参数填 '{task_id}')。",
                        f"Command started asynchronously (sandbox callback mode), task_id={task_id}. "
                        f"Call the task_wait tool to wait for completion and get the result "
                        f"(pass task_id='{task_id}').",
                        active_language(),
                    ),
                    data={
                        "task_id": task_id,
                        "status": "running",
                        "mode": "p11_sandbox_callback",
                        "session_id": session_id,
                        "command": command,
                    },
                )
            logger.info(f"shell_execute P11 mode failed, falling back to asyncio.Task: task_id={task_id}")

        # 降级模式: asyncio.Task 后台执行(原始路径)
        # E3白名单扩展: 该路径完成通知不经沙箱回调端点,依赖注入的进程内完成
        # 回流通知器唤醒挂起会话——通知器缺失时不登记绑定(task_wait不挂起,
        # 走既有阻塞等待,防会话卡死)
        await self._bind_async_handle(task_id, requires_notifier=True)
        background_task = asyncio.create_task(
            self._run_shell_background(
                task_id=task_id,
                session_id=session_id,
                exec_dir=exec_dir,
                command=command,
                timeout=effective_timeout,
            ),
            name=f"shell_async_{task_id}",
        )
        self._background_tasks[task_id] = background_task

        logger.info(
            f"shell_execute async task started (asyncio.Task mode): task_id={task_id}, "
            f"session_id={session_id}, command={command[:50]}, timeout={effective_timeout}s"
        )

        return ToolResult(
            success=True,
            message=pick_localized(
                f"命令已异步启动,task_id={task_id}。"
                f"请调用 task_wait 工具等待完成并获取结果(task_id 参数填 '{task_id}')。",
                f"Command started asynchronously, task_id={task_id}. "
                f"Call the task_wait tool to wait for completion and get the result "
                f"(pass task_id='{task_id}').",
                active_language(),
            ),
            data={
                "task_id": task_id,
                "status": "running",
                "session_id": session_id,
                "command": command,
            },
        )

    async def _exec_sync_and_inject_session(
            self,
            session_id: str,
            exec_dir: str,
            command: str,
            timeout: Optional[int],
    ) -> ToolResult:
        """同步执行 shell 命令并回注 session_id 到结果(批次42修复)

        背景: 批次41 让 session_id/exec_dir 可选后,LLM 省略 session_id 时
        `AgentTaskRunner._handle_tool_event` 无法回读控制台输出,导致前端
        永远显示"等待命令输出..."。本方法在同步执行后将 session_id 注入到
        ToolResult.data,供 _handle_tool_event 在 function_args 缺失时回读。

        注入策略(不破坏沙箱原始返回结构):
        - data 为 dict: 直接添加 session_id key(不覆盖已有值)
        - data 为 None: 设置 data = {"session_id": session_id}
        - data 为其他类型: 包装为 {"session_id": ..., "output": data}

        S0.1 兼容(2026-08-22): 沙箱 exec-command 仅内联等待5秒,长命令返回
        status=running。同步模式必须在此轮询收割至完成,等价于沙箱修复前的
        "阻塞至完成"行为;否则 LLM 会拿到 running 后误用 task_wait 死等
        (task_wait 仅服务 async_mode 注册的回调任务)。
        """
        result = await self.sandbox.exec_command(session_id, exec_dir, command, timeout)

        # 沙箱返回 running 时进入收割轮询,直至命令完成或总超时
        if self._is_running_result(result):
            logger.info(f"synchronous command still running, entering poll-harvest: session={session_id}, timeout={timeout}s")
            result = await self._poll_until_completed(session_id, command, timeout)

        # 回注 session_id 供前端控制台读取(批次42)
        try:
            if isinstance(result.data, dict):
                result.data.setdefault("session_id", session_id)
            elif result.data is None:
                result.data = {"session_id": session_id}
            else:
                # 沙箱返回非 dict 类型(如纯字符串),包装保留原数据
                result.data = {"session_id": session_id, "output": result.data}
        except Exception as e:
            logger.warning(f"shell_execute failed to inject session_id (non-blocking): {e}")
        return result

    @staticmethod
    def _is_running_result(result: ToolResult) -> bool:
        """判断沙箱 exec_command 结果是否为"命令仍在运行"状态"""
        return (
                isinstance(result.data, dict)
                and result.data.get("status") == "running"
                and result.data.get("returncode") is None
        )

    async def _publish_poll_heartbeat(self, session_id: str, elapsed_seconds: int) -> None:
        """发布收割轮询进度心跳(方案C,全容错)

        心跳经上层注入的发布器写入任务输出流(is_streaming=True,仅推SSE不写DB):
        SSE消费侧重置无事件超时计时器,前端isHeartbeatMessage自动过滤不污染对话。
        任意环节失败(发布器未注入/Redis不可达)仅记日志,绝不阻断轮询主流程。
        """
        if self._progress_notifier is None:
            return
        try:
            await self._progress_notifier(pick_localized(
                f"命令仍在沙箱中执行(已等待{elapsed_seconds}秒),请稍候...",
                f"The command is still running in the sandbox ({elapsed_seconds}s elapsed), please wait...",
                active_language(),
            ))
        except Exception as e:
            logger.warning(
                f"harvest heartbeat publish failed (does not block polling): session={session_id}, error={e}"
            )

    async def _poll_until_completed(
            self,
            session_id: str,
            command: str,
            timeout: Optional[int],
    ) -> ToolResult:
        """轮询等待运行中的命令完成(同步模式收割)

        循环调用 wait_process(单轮60s)直至命令返回退出码;沙箱侧命令自身
        带 timeout 包装,最终必然以 completed(含超时退出码124/137)结束。
        总超时(_SYNC_POLL_MAX_SECONDS 上限)后返回当前输出与 running 状态,
        LLM 可凭 session_id 通过 read_shell_output 续读,避免无限阻塞。

        心跳: 每 _POLL_HEARTBEAT_SECONDS 秒发布一次进度事件,重置任务层
        无事件超时计时器(生产实锤: 沙箱内pip安装大依赖>10分钟被300s误杀)。
        """
        total_seconds = timeout if (timeout and timeout > 0) else _DEFAULT_ASYNC_TIMEOUT
        total_seconds = min(total_seconds, _SYNC_POLL_MAX_SECONDS)
        deadline = time.monotonic() + total_seconds
        consecutive_errors = 0
        poll_started_at = time.monotonic()
        last_heartbeat_at = poll_started_at

        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            slice_seconds = min(_SYNC_POLL_SLICE_SECONDS, max(1, int(remaining)))
            try:
                wait_ret = await self.sandbox.wait_process(session_id, seconds=slice_seconds)
                consecutive_errors = 0
            except Exception as e:
                consecutive_errors += 1
                logger.warning(
                    f"wait_process raised an error ({consecutive_errors} times): session={session_id}, error={e}"
                )
                if consecutive_errors >= 3:
                    return ToolResult(
                        success=False,
                        message=pick_localized(
                            f"等待命令完成时通信异常: {e}",
                            f"Communication error while waiting for the command to finish: {e}",
                            active_language(),
                        ),
                        data={"session_id": session_id, "command": command, "status": "error"},
                    )
                await asyncio.sleep(1)
                continue

            wait_data = wait_ret.data if isinstance(wait_ret.data, dict) else {}
            if wait_ret.success and wait_data.get("returncode") is not None:
                return await self._collect_completed_result(session_id, command, wait_data["returncode"])

            # 方案B边界修复: 会话被沙箱TTL回收(404)时输出不可再得,
            # 立即终止轮询并提示LLM重新执行(省略session_id会自动新建默认会话),
            # 避免僵尸循环空转打满收割deadline
            if wait_ret.code == 404:
                logger.warning(f"Shell session reclaimed by sandbox, terminating harvest polling: session={session_id}")
                return ToolResult(
                    success=False,
                    message=pick_localized(
                        f"Shell会话(session_id={session_id})已被系统回收,"
                        f"请重新执行命令获取输出(可省略session_id自动使用新会话)",
                        f"Shell session (session_id={session_id}) has been reclaimed by the system. "
                        f"Run the command again to get output (omit session_id to use a new session).",
                        active_language(),
                    ),
                    data={"session_id": session_id, "command": command, "status": "session_recycled"},
                )

            # wait_process 单轮超时(400)属正常,继续下一轮
            now = time.monotonic()
            if now - last_heartbeat_at >= _POLL_HEARTBEAT_SECONDS:
                last_heartbeat_at = now
                await self._publish_poll_heartbeat(
                    session_id, int(now - poll_started_at)
                )
            await asyncio.sleep(0.2)

        # 总超时: 返回当前输出与 running 状态供 LLM 决策(续读或放弃)
        logger.warning(f"synchronous command harvest overall timeout ({total_seconds}s): session={session_id}")
        read_data = {}
        try:
            read_ret = await self.sandbox.read_shell_output(session_id)
            if isinstance(read_ret.data, dict):
                read_data = read_ret.data
        except Exception as e:
            logger.warning(f"failed to read output after timeout: session={session_id}, error={e}")
        partial_output = read_data.get("output", "")
        return ToolResult(
            success=True,
            message=pick_localized(
                f"命令等待{total_seconds}秒仍未结束。已产生的输出已保留在 output 字段"
                f"({len(partial_output)} 字符),请先基于已有结果判断是否需要继续;"
                f"确需继续时用 read_shell_output 续读,不要原样重跑整段命令。",
                f"The command is still running after {total_seconds}s. Partial output is kept in the "
                f"output field ({len(partial_output)} chars); decide from it whether to continue. "
                f"If needed, continue reading with read_shell_output; do not re-run the whole command.",
                active_language(),
            ),
            data={
                "session_id": session_id,
                "command": command,
                "status": "running",
                "returncode": None,
                "timed_out": True,
                "output": partial_output,
            },
        )

    async def _collect_completed_result(
            self,
            session_id: str,
            command: str,
            returncode: int,
    ) -> ToolResult:
        """命令完成后读取完整输出并组装 completed 结果"""
        read_ret: Optional[ToolResult] = None
        read_data: dict = {}
        try:
            read_ret = await self.sandbox.read_shell_output(session_id)
            if isinstance(read_ret.data, dict):
                read_data = read_ret.data
        except Exception as e:
            logger.warning(f"failed to read command output (return code is sufficient): session={session_id}, error={e}")
        return ToolResult(
            success=True,
            message=read_ret.message if (read_ret and read_data) else "",
            data={
                "session_id": session_id,
                "command": command,
                "status": "completed",
                "returncode": returncode,
                "output": read_data.get("output", ""),
            },
        )

    async def _try_p11_mode(
            self,
            task_id: str,
            session_id: str,
            exec_dir: str,
            command: str,
            timeout: int,
    ) -> bool:
        """沙箱回调模式(Batch 40 / 方向1)

        在沙箱内运行 wrapper 脚本,命令独立于 API 进程执行:
        1. 写入 wrapper 脚本到沙箱 /tmp/p11_wrapper_{task_id}.py
        2. 后台启动 wrapper(nohup ... &),立即返回
        3. wrapper 运行命令 → 写结果到 /tmp/task_status/{task_id}.json
        4. callback_agent 读取状态文件 → HTTP POST 回调 API
        5. API 回调端点 → TaskCallbackManager.notify() → task_wait 唤醒

        Returns:
            True 表示 启动成功, False 表示失败(调用方降级到 asyncio.Task)
        """
        wrapper_path = TASK_WRAPPER_PATH_TEMPLATE.format(task_id=task_id)
        try:
            # 1.写入 wrapper 脚本到沙箱(状态目录占位符替换为契约值)
            wrapper_script = _P11_WRAPPER_TEMPLATE.replace("__TASK_STATUS_DIR__", TASK_STATUS_DIR)
            await self.sandbox.write_file(wrapper_path, wrapper_script)

            # 2.后台启动 wrapper(引号转义命令参数)
            # 使用 nohup + & 实现后台运行, exec_command 应立即返回
            escaped_command = command.replace("'", "'\"'\"'")
            bg_command = (
                f"nohup python3 {wrapper_path} '{task_id}' '{exec_dir}' "
                f"'{escaped_command}' '{timeout}' '{_API_CALLBACK_URL}' "
                f"> /dev/null 2>&1 &"
            )
            result = await self.sandbox.exec_command(
                session_id, exec_dir, bg_command, timeout=10,
            )
            # exec_command 返回即表示后台启动成功(不等待命令完成)
            if not result.success:
                logger.warning(
                    f"P11 wrapper start failed: task_id={task_id}, msg={result.message}"
                )
                return False

            # 3.启动自检(十五轮E2E实证教训): nohup启动成功≠脚本存活——wrapper
            #    启动期崩溃(语法/解释器/权限)时回调永不抵达,已登记E3绑定的
            #    挂起会话将永久WAITING。wrapper首行即写初始状态文件,延迟探测
            #    其存在性,缺失则判定失败降级asyncio路径(完成走进程内通知器,
            #    挂起回流可达)
            await asyncio.sleep(_P11_BOOTSTRAP_PROBE_DELAY_SECONDS)
            probe = await self.sandbox.read_file(
                f"{TASK_STATUS_DIR}/{task_id}.json", max_length=200,
            )
            if not probe.success:
                logger.warning(
                    f"P11 wrapper startup self-check failed (status file not generated, likely wrapper "
                    f"crashed during startup): task_id={task_id}, falling back to asyncio path"
                )
                return False

            logger.info(f"P11 wrapper started in background: task_id={task_id}, wrapper={wrapper_path}")
            return True

        except Exception as e:
            logger.warning(f"P11 mode raised an error (falling back to asyncio.Task): task_id={task_id}, error={e}")
            return False

    async def _bind_async_handle(
            self, task_id: str, requires_notifier: bool = False,
    ) -> None:
        """E3句柄绑定登记(登记即声明"挂起回流可达",失败降级阻塞等待)

        Args:
            task_id: 异步任务ID
            requires_notifier: True=进程内完成路径(asyncio降级),仅在回流通知器
                已注入时登记(无通知器则挂起后无人唤醒,须保持阻塞等待语义)
        """
        if self._async_registry is None or not self._agent_session_id:
            return
        if requires_notifier and self._async_completion_notifier is None:
            return
        try:
            from app.core.metrics import observe_async_tool
            if await self._async_registry.bind(task_id, self._agent_session_id):
                observe_async_tool("bound")
        except Exception as e:
            logger.warning(f"E3 handle binding registration failed (fallback to blocking wait): task_id={task_id}, error={e}")

    async def _run_shell_background(
            self,
            task_id: str,
            session_id: str,
            exec_dir: str,
            command: str,
            timeout: int,
    ) -> None:
        """后台执行 shell 命令,完成后通知回调管理器

        异常隔离: 任何异常都不会抛出,统一转为失败 payload 通知等待方
        """
        payload: dict
        try:
            result = await self.sandbox.exec_command(session_id, exec_dir, command, timeout)
            payload = {
                "success": result.success,
                "message": result.message or "",
                "data": result.data,
            }
            logger.info(
                f"shell_execute async task completed: task_id={task_id}, "
                f"success={result.success}"
            )
        except asyncio.CancelledError:
            logger.info(f"shell_execute async task cancelled: task_id={task_id}")
            payload = {
                "success": False,
                "message": pick_localized("任务已取消", "Task cancelled", active_language()),
                "data": None,
            }
            raise
        except Exception as e:
            logger.exception(
                f"shell_execute async task raised an error: task_id={task_id}, error={e}"
            )
            payload = {
                "success": False,
                "message": pick_localized(
                    f"命令执行异常: {str(e)}",
                    f"Command execution error: {str(e)}",
                    active_language(),
                ),
                "data": None,
            }
        finally:
            # 通知等待方(无论成功/失败/取消)
            try:
                await self._callback_manager.notify(task_id, payload)
            except Exception as notify_err:
                logger.error(
                    f"shell_execute async task notification failed: task_id={task_id}, "
                    f"error={notify_err}"
                )
            # E3白名单扩展: 进程内完成回流(本路径不经沙箱回调端点,挂起会话
            # 由此通知器驱动唤醒;未注入/异常均不阻断通知已完成的事实)
            if self._async_completion_notifier is not None:
                try:
                    await self._async_completion_notifier(task_id, payload)
                except Exception as wake_err:
                    logger.warning(
                        f"shell_execute async task wake-up scheduling failed: task_id={task_id}, "
                        f"error={wake_err}"
                    )
            # 清理后台任务追踪表
            self._background_tasks.pop(task_id, None)

    def cancel_background_tasks(self) -> None:
        """取消所有后台异步任务(会话停止时调用)

        同步操作,不等待任务完成。已取消的任务会通过 _run_shell_background
        的 finally 块通知等待方(若存在)。
        """
        if not self._background_tasks:
            return
        for task_id, task in list(self._background_tasks.items()):
            if not task.done():
                task.cancel()
                logger.info(f"cancelled shell async task: task_id={task_id}")
        self._background_tasks.clear()

    @tool(
        name="task_cancel",
        description=(
            "取消一个异步任务(shell_execute async_mode=true 或 MCP 工具 mcp_* async_mode=true "
            "返回的 task_id)。适用场景: 任务疑似僵死(多轮 task_wait 超时且产物文件无进展)、"
            "或已不需要该任务结果。取消后,等待中的 task_wait 会立即收到'任务已被取消'结果。"
            "注意: MCP 异步任务仅取消本地等待与回调注册,不终止远端执行。"
        ),
        parameters={
            "task_id": {
                "type": "string",
                "description": "异步任务的唯一标识符(启动时返回的原始 task_id,形如 'shell_xxx' 或 'mcp_xxx')",
            },
        },
        required=["task_id"],
    )
    async def task_cancel(self, task_id: str) -> ToolResult:
        """取消异步任务

        Args:
            task_id: 任务标识

        Returns:
            ToolResult: 取消结果
        """
        if not self._callback_manager:
            return ToolResult(
                success=False, message=pick_localized(
                    "异步任务回调未启用,无可取消的异步任务",
                    "Async task callbacks are disabled; there is no async task to cancel",
                    active_language(),
                ),
            )
        if not task_id:
            return ToolResult(success=False, message=pick_localized(
                "task_id 不能为空", "task_id cannot be empty", active_language(),
            ))
        # 防注入: task_id 由系统生成({前缀}_{12位hex}),非法格式直接拒绝
        if not _TASK_ID_PATTERN.match(task_id):
            return ToolResult(
                success=False,
                message=pick_localized(
                    f"task_id[{task_id}]格式非法,必须使用异步工具启动时返回的原始 task_id"
                    f"(形如 shell_a1b2c3d4e5f6),严禁自行构造或拼接其他内容",
                    f"Invalid task_id [{task_id}]; use the original task_id returned when the async "
                    f"tool started (e.g. shell_a1b2c3d4e5f6). Do not construct or concatenate one.",
                    active_language(),
                ),
            )

        # 快速失败: 未注册任务(从未启动/已完成并被读取/已过期)
        try:
            registered = await self._callback_manager.is_registered(task_id)
        except Exception as e:
            logger.warning(
                f"task_cancel failed to query task registration status (continuing to cancel): task_id={task_id}, error={e}"
            )
            registered = True
        if not registered:
            return ToolResult(
                success=False,
                message=pick_localized(
                    f"任务[{task_id}]不存在或已完成,无需取消",
                    f"Task [{task_id}] does not exist or has already finished; no cancel needed",
                    active_language(),
                ),
                data={"task_id": task_id, "status": "not_found"},
            )

        # 路径1: asyncio 降级模式(句柄在本进程追踪表) → 取消即由 finally 通知
        background_task = self._background_tasks.get(task_id)
        if background_task is not None and not background_task.done():
            background_task.cancel()
            logger.info(f"task_cancel cancelled asyncio background task: task_id={task_id}")
            return ToolResult(
                success=True,
                message=pick_localized(
                    f"任务[{task_id}]已取消,等待中的 task_wait 将立即收到取消结果",
                    f"Task [{task_id}] has been cancelled; a waiting task_wait will receive "
                    f"the cancellation result immediately",
                    active_language(),
                ),
                data={"task_id": task_id, "status": "cancelled", "mode": "asyncio"},
            )

        # 路径2: P11 沙箱回调模式 → 沙箱侧杀 wrapper 进程并清状态文件
        if task_id.startswith("shell_"):
            kill_command = (
                f"pkill -f 'p11_wrapper_{task_id}' ; "
                f"rm -f {TASK_STATUS_DIR}/{task_id}.json"
            )
            try:
                await self.sandbox.exec_command(
                    f"shell_{uuid.uuid4().hex[:12]}", "/tmp", kill_command, timeout=10,
                )
            except Exception as e:
                # kill 失败不阻断取消语义: wrapper 有自身 timeout 兜底,
                # 取消通知仍发出(等待方按已取消处理,不再消费该任务)
                logger.warning(
                    f"task_cancel sandbox-side cleanup failed (continuing to notify cancellation): task_id={task_id}, error={e}"
                )
            cancel_mode = "p11_sandbox"
        else:
            # 路径3: MCP 异步任务 → 远端无法终止,仅本地取消等待
            cancel_mode = "mcp_local_only"

        # 通知等待方(P11/MCP路径;不调用 callback_manager.cancel 清理stream,
        # 避免删掉本条通知导致等待方读不到,由等待方消费或stream TTL兜底清理)
        try:
            await self._callback_manager.notify(
                task_id,
                {
                    "success": False,
                    "message": pick_localized(
                        f"任务[{task_id}]已被 task_cancel 取消",
                        f"Task [{task_id}] was cancelled by task_cancel",
                        active_language(),
                    ),
                    "data": {"task_id": task_id, "status": "cancelled"},
                },
            )
        except Exception as e:
            logger.error(f"task_cancel notification failed: task_id={task_id}, error={e}")

        remote_note = (
            "" if cancel_mode == "p11_sandbox"
            else pick_localized(
                "(MCP 任务仅取消本地等待,远端执行不受影响)",
                "(MCP task: only the local wait is cancelled; remote execution is unaffected)",
                active_language(),
            )
        )
        return ToolResult(
            success=True,
            message=pick_localized(
                f"任务[{task_id}]已取消{remote_note},等待中的 task_wait 将立即收到取消结果",
                f"Task [{task_id}] has been cancelled{remote_note}; a waiting task_wait will "
                f"receive the cancellation result immediately",
                active_language(),
            ),
            data={"task_id": task_id, "status": "cancelled", "mode": cancel_mode},
        )

    @tool(
        name="shell_read_output",
        description="查看指定 Shell 会话的内容。用于检查命令执行结果或监控输出。",
        parameters={
            "session_id": {
                "type": "string",
                "description": "目标 Shell 会话的唯一标识符",
            },
        },
        required=["session_id"],
    )
    async def shell_read_output(self, session_id: str) -> ToolResult:
        """读取 Shell 会话输出

        Args:
            session_id: Shell 会话 ID

        Returns:
            ToolResult: 输出内容
        """
        return await self.sandbox.read_shell_output(session_id)

    @tool(
        name="shell_wait_process",
        description="等待指定 Shell 会话中正在运行的进程返回。在运行耗时较长的命令后使用。",
        parameters={
            "session_id": {
                "type": "string",
                "description": "目标 Shell 会话的唯一标识符",
            },
            "seconds": {
                "type": "integer",
                "description": "可选参数, 等待时长（秒）",
            }
        },
        required=["session_id"],
    )
    async def shell_wait_process(self, session_id: str, seconds: Optional[int] = None) -> ToolResult:
        """等待 Shell 会话中的进程结束

        Args:
            session_id: Shell 会话 ID
            seconds: 等待秒数

        Returns:
            ToolResult: 等待结果
        """
        return await self.sandbox.wait_process(session_id, seconds)

    @tool(
        name="shell_write_input",
        description="向指定 Shell 会话中正在运行的进程写入输入。用于响应交互式命令提示符。",
        parameters={
            "session_id": {
                "type": "string",
                "description": "目标 Shell 会话的唯一标识符",
            },
            "input_text": {
                "type": "string",
                "description": "要写入进程的输入内容",
            },
            "press_enter": {
                "type": "boolean",
                "description": "输入后是否按下回车键",
            }
        },
        required=["session_id", "input_text", "press_enter"],
    )
    async def shell_write_input(
            self,
            session_id: str,
            input_text: str,
            press_enter: str,
    ) -> ToolResult:
        """向运行中的进程写入输入

        Args:
            session_id: Shell 会话 ID
            input_text: 输入文本
            press_enter: 是否追加回车

        Returns:
            ToolResult: 写入结果
        """
        return await self.sandbox.write_shell_input(session_id, input_text, press_enter)

    @tool(
        name="shell_kill_process",
        description="在指定 Shell 会话中终止正在运行的进程。用于停止长时间运行的进程或处理卡死的命令。",
        parameters={
            "session_id": {
                "type": "string",
                "description": "目标 Shell 会话的唯一标识符",
            },
        },
        required=["session_id"],
    )
    async def shell_kill_process(self, session_id: str) -> ToolResult:
        """终止 Shell 会话中的进程

        Args:
            session_id: Shell 会话 ID

        Returns:
            ToolResult: 终止结果
        """
        return await self.sandbox.kill_process(session_id)
