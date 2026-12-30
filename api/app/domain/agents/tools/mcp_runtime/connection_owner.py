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

"""MCP 连接 owner 与会话束。

负责 Owner-Task-per-connection 的后台任务循环、请求分发、心跳、令牌轮换判定、
退避重连与关闭清理；原 mcp_registry 继续再导出。
"""
import asyncio
import hashlib
import logging
import random
import time
from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import dataclass
from typing import (
    Any,
    Callable,
    Dict,
    List,
    Optional,
)

import anyio

from app.core.config import get_settings
from app.domain.app_config.models.app_config import MCPServerAuthScheme, MCPServerConfig
from app.domain.agents.tools.mcp_runtime.auth import build_auth_headers

from mcp.client.streamable_http import streamablehttp_client

logger = logging.getLogger(__name__)

# 连接层超时(对齐MCPClientManager既有常量语义)
_CONNECT_TIMEOUT = 10     # HTTP传输建立超时(秒)
_INIT_TIMEOUT = 30        # initialize握手超时(秒)
_LIST_TOOLS_TIMEOUT = 15  # list_tools超时(秒)
_PING_TIMEOUT = 5         # 心跳ping超时(秒)


def _token_fingerprint(token: Optional[str]) -> str:
    """令牌指纹(令牌轮换比对,不落明文)"""
    if not token:
        return ""
    return hashlib.sha1(token.encode("utf-8")).hexdigest()[:16]


@dataclass
class _SessionBundle:
    """会话束: 统一真实streamable_http与测试假会话的连接抽象"""
    session: Any                      # 具备initialize/list_tools/call_tool/send_ping
    teardown: Callable[[], Any]       # 异步关闭(释放传输上下文)


def _real_session_factory(url: str, headers: Dict[str, Any]) -> Any:
    """真实连接工厂: 返回异步上下文管理器(由Owner显式__aenter__/teardown)

    注意必须为同步函数: 调用方按"工厂产出上下文管理器"使用,
    若声明为async则返回协程,__aenter__必然失败导致所有连接建立不了。
    """
    from mcp import ClientSession
    from mcp.client.streamable_http import streamablehttp_client

    @asynccontextmanager
    async def _ctx():
        # 生成的上下文必须由Owner任务完整__aexit__: anyio取消作用域绑定进入任务,
        # 仅关闭内部AsyncExitStack而遗留生成器,会被GC在另一任务finalize并报
        # "Attempted to exit cancel scope in a different task",同时取消在建调用
        async with AsyncExitStack() as stack:
            transport = await stack.enter_async_context(
                streamablehttp_client(url=url, headers=headers, timeout=_CONNECT_TIMEOUT)
            )
            read_stream, write_stream = transport[0], transport[1]
            session = await stack.enter_async_context(ClientSession(read_stream, write_stream))
            yield _SessionBundle(
                session=session,
                teardown=stack.aclose,
            )

    return _ctx()


@dataclass
class _PoolRequest:
    """调用方投递到Owner inbox的单次调用请求"""
    tool: str
    arguments: Dict[str, Any]
    future: "asyncio.Future"
    timeout: float


class _ConnectionOwner:
    """单连接Owner Task: 独占连接上下文与请求分发

    生命周期: start()启动后台Task → 建连成功置ready并发布tools →
    serve循环(分发请求/心跳/令牌轮换检测/空闲回收) → 异常退避重连 → close()退出。
    退出时触发on_close回调(注册表回收条目与用户级密钥资源)。
    """

    def __init__(
        self,
        server_name: str,
        server_config: MCPServerConfig,
        session_factory: Callable[[str, Dict[str, Any]], Any],
        on_state_change: Callable[[str, bool], None],
        user_key_reader: Optional[Callable[[str], Optional[str]]] = None,
        on_connect_failure: Optional[Callable[[str], None]] = None,
    ) -> None:
        self.server_name = server_name
        self.server_config = server_config
        self._session_factory = session_factory
        self._on_state_change = on_state_change
        self._on_connect_failure = on_connect_failure
        self._user_key_reader = user_key_reader
        self._on_close: Optional[Callable[[], None]] = None
        self._inbox: "asyncio.Queue[Optional[_PoolRequest]]" = asyncio.Queue()
        self._close_requested = False
        self._reconnect_requested = False
        self.task: Optional[asyncio.Task] = None
        self.ready = asyncio.Event()
        # 最近一次建连尝试失败标记: 置位后本轮/后续轮次立即跳过该服务,
        # 不再空等就绪超时(坏服务每轮拖满45s的根因); 建连成功后清除
        self.first_attempt_failed = asyncio.Event()
        self.tools: List[Any] = []
        self.last_activity = time.monotonic()
        self.last_heal_at = 0.0
        self.token_fingerprint = ""
        self._current_teardown: Optional[Callable[[], Any]] = None
        self._backoff = 1.0

    def bind_on_close(self, callback: Callable[[], None]) -> None:
        """绑定连接池退出回调

        Args:
            callback: 退出时调用的回收回调
        """
        self._on_close = callback

    # ==================== 对外接口(调用方任务执行) ====================

    def start(self) -> None:
        """启动连接池后台任务"""
        if self.task is None or self.task.done():
            self.task = asyncio.create_task(
                self._run(), name=f"mcp_pool_{self.server_name}_{id(self):x}"
            )

    async def call(self, tool: str, arguments: Dict[str, Any], timeout: float) -> Any:
        """投递调用请求并等待结果

        Args:
            tool: 工具名
            arguments: 工具参数
            timeout: 等待超时秒数

        Returns:
            Any: 工具调用结果
        """
        request = _PoolRequest(
            tool, arguments, asyncio.get_running_loop().create_future(), timeout
        )
        await self._inbox.put(request)
        return await asyncio.wait_for(request.future, timeout)

    async def request_reconnect(self) -> None:
        """请求重建连接(令牌轮换/登录失效自愈),幂等"""
        if self._close_requested:
            return
        if not self._reconnect_requested:
            self._reconnect_requested = True
            await self._inbox.put(None)  # 唤醒serve循环触发重建

    async def request_close(self) -> None:
        """请求关闭并等待Owner退出(注册表下线/空闲回收)"""
        self._close_requested = True
        await self._inbox.put(None)
        if self.task is not None:
            await asyncio.gather(self.task, return_exceptions=True)

    async def wait_ready(self, timeout: float) -> str:
        """等待连接就绪

        Args:
            timeout: 等待超时秒数

        Returns:
            str: 就绪状态标识
        """
        if self.ready.is_set():
            return "ready"
        if self.first_attempt_failed.is_set():
            return "failed"
        ready_task = asyncio.create_task(self.ready.wait())
        failed_task = asyncio.create_task(self.first_attempt_failed.wait())
        try:
            await asyncio.wait(
                {ready_task, failed_task},
                timeout=timeout,
                return_when=asyncio.FIRST_COMPLETED,
            )
        finally:
            for task in (ready_task, failed_task):
                if not task.done():
                    task.cancel()
            await asyncio.gather(ready_task, failed_task, return_exceptions=True)
        if self.ready.is_set():
            return "ready"
        if self.first_attempt_failed.is_set():
            return "failed"
        return "timeout"

    # ==================== Owner Task内部(独占执行) ====================

    async def _run(self) -> None:
        from app.core.metrics import (
            mcp_pool_connection_closed,
            mcp_pool_connection_opened,
        )

        mcp_pool_connection_opened()
        try:
            while not self._close_requested:
                session = None
                try:
                    session = await self._connect()
                except asyncio.CancelledError:
                    raise
                except Exception as e:
                    # 建连失败也要落到健康视图: 否则面板只能显示unknown,无法解释不可达
                    if self._on_connect_failure is not None:
                        self._on_connect_failure(self.server_name)
                    # 置位失败标记: 正在等本轮就绪的调用方立即返回,不再空等超时
                    self.first_attempt_failed.set()
                    wait = self._next_backoff()
                    logger.warning(
                        f"MCP connection [{self.server_name}] failed to establish ({e}), "
                        f"retrying in {wait:.1f}s"
                    )
                    await asyncio.sleep(wait)
                    continue

                self._backoff = 1.0
                self._reconnect_requested = False
                self.ready.set()
                self.first_attempt_failed.clear()
                self._on_state_change(self.server_name, True)
                try:
                    await self._serve(session)
                except asyncio.CancelledError:
                    raise
                except Exception as e:
                    # 心跳/传输中断(如对端重启): 记录后走外层退避重建,不终止Owner
                    logger.warning(f"MCP connection [{self.server_name}] interrupted ({e}), preparing to rebuild")
                finally:
                    self.ready.clear()
                    self._on_state_change(self.server_name, False)
                    await self._teardown()
                # 连接中断后短暂退避再重建(对端重启/网络抖动)
                await asyncio.sleep(self._next_backoff())
        finally:
            mcp_pool_connection_closed()
            if self._on_close is not None:
                try:
                    self._on_close()
                except Exception as e:
                    logger.debug(f"MCP connection [{self.server_name}] close callback raised an error (ignored): {e}")

    async def _connect(self) -> Any:
        """建立连接(现取最新用户密钥构建请求头),握手并缓存工具列表"""
        api_key = self._resolve_current_key()
        headers = build_auth_headers(self.server_name, self.server_config, user_api_key=api_key)
        self.token_fingerprint = _token_fingerprint(api_key)

        ctx = self._session_factory(self.server_config.url, headers)
        bundle = await ctx.__aenter__()
        try:
            with anyio.fail_after(_INIT_TIMEOUT):
                await bundle.session.initialize()
            with anyio.fail_after(_LIST_TOOLS_TIMEOUT):
                response = await bundle.session.list_tools()
            self.tools = list(response.tools) if response else []
            # 关闭顶层上下文(内含stack.aclose),保证生成器在Owner任务内结束
            async def _close_context() -> None:
                await ctx.__aexit__(None, None, None)

            self._current_teardown = _close_context
            logger.info(
                f"MCP connection [{self.server_name}] ready, "
                f"providing {len(self.tools)} tools (credential fingerprint {self.token_fingerprint or 'none'})"
            )
            return bundle.session
        except BaseException:
            try:
                await ctx.__aexit__(None, None, None)
            except Exception as cleanup_error:
                logger.debug(f"MCP connection [{self.server_name}] handshake failure cleanup raised an error (ignored): {cleanup_error}")
            raise

    async def _serve(self, session: Any) -> None:
        """分发循环: 请求派发/心跳探活/令牌轮换检测/空闲回收"""
        settings = get_settings()
        heartbeat = max(1.0, float(settings.mcp_pool_heartbeat_seconds))
        idle_ttl = max(0.0, float(settings.mcp_pool_idle_ttl_seconds))
        while not self._close_requested:
            if self._reconnect_requested:
                return
            try:
                item = await asyncio.wait_for(self._inbox.get(), timeout=heartbeat)
            except asyncio.TimeoutError:
                # 心跳周期无请求: 依次执行存活探测/轮换检测/空闲回收
                await self._heartbeat(session)
                if self._detect_token_rotation():
                    logger.info(f"MCP connection [{self.server_name}] token rotation detected, proactively rebuilding")
                    return
                if idle_ttl > 0 and time.monotonic() - self.last_activity > idle_ttl:
                    logger.info(f"MCP connection [{self.server_name}] reclaimed after idle timeout")
                    self._close_requested = True
                    return
                continue
            if item is None:
                continue  # 控制唤醒(reconnect/close由循环头判定)
            self.last_activity = time.monotonic()
            # 必须在Owner任务内串行派发: MCP会话的传输上下文绑定其创建任务,
            # 跨任务使用会一直等待(实测调用侧120s超时);单请求超时由_dispatch内的
            # fail_after兜底,并发上限由call侧信号量控制
            await self._dispatch(session, item)

    async def _dispatch(self, session: Any, request: _PoolRequest) -> None:
        try:
            with anyio.fail_after(request.timeout):
                result = await session.call_tool(request.tool, request.arguments)
            if not request.future.done():
                request.future.set_result(result)
        except TimeoutError:
            # 与服务端失联(响应可能走SSE回流): 放弃本次并重建连接,避免Owner被卡死
            logger.warning(
                f"MCP connection [{self.server_name}] call to {request.tool} timed out (>{request.timeout}s), preparing to rebuild"
            )
            if not request.future.done():
                request.future.set_exception(asyncio.TimeoutError())
            self._reconnect_requested = True
        except asyncio.CancelledError:
            if not request.future.done():
                request.future.set_exception(RuntimeError("MCP调用被取消"))
        except BaseException as e:
            if not request.future.done():
                request.future.set_exception(e)
            # 传输级损坏(资源关闭/管道断裂)标记重连,协议/业务异常不重连
            if isinstance(e, (anyio.BrokenResourceError, anyio.ClosedResourceError, ConnectionError)):
                self._reconnect_requested = True
                await self._inbox.put(None)

    async def _heartbeat(self, session: Any) -> None:
        """存活探测: ping失败即视为连接损坏,交由外层重建"""
        try:
            with anyio.fail_after(_PING_TIMEOUT):
                await session.send_ping()
        except NotImplementedError:
            pass  # 服务端/会话不支持ping时跳过(由真实调用暴露故障)
        except Exception as e:
            logger.warning(f"MCP connection [{self.server_name}] heartbeat failed ({e}), triggering reconnect")
            raise

    def _resolve_current_key(self) -> Optional[str]:
        """现取当前用户密钥(user_api_key读密钥快照供头构建与轮换比对)"""
        if self.server_config.resolved_auth_scheme != MCPServerAuthScheme.USER_API_KEY:
            return None
        if self._user_key_reader is None:
            return None
        try:
            token = self._user_key_reader(self.server_name)
            return str(token) if token else None
        except Exception:
            return None

    def _detect_token_rotation(self) -> bool:
        """密钥轮换检测(仅user_api_key): 当前密钥与建连指纹不一致→需重建"""
        if self.server_config.resolved_auth_scheme != MCPServerAuthScheme.USER_API_KEY:
            return False
        if self._user_key_reader is None:
            return False
        current = self._resolve_current_key()
        if not current:
            return False
        return _token_fingerprint(current) != self.token_fingerprint

    async def _teardown(self) -> None:
        teardown, self._current_teardown = self._current_teardown, None
        if teardown is not None:
            try:
                await teardown()
            except Exception as e:
                logger.debug(f"MCP connection [{self.server_name}] close cleanup raised an error (ignored): {e}")

    def _next_backoff(self) -> float:
        """指数退避(1→2→4→...封顶+抖动)"""
        settings = get_settings()
        cap = max(1.0, float(settings.mcp_pool_reconnect_max_backoff_seconds))
        wait = min(self._backoff, cap)
        self._backoff = min(self._backoff * 2, cap)
        return wait * (0.75 + random.random() * 0.5)
