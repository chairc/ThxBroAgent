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

"""MCP连接注册表(Owner-Task-per-connection,P2连接层核心)

相对任务级MCPClientManager的演进目标:
1.连接复用: 进程级持有跨任务共享连接,任务初始化零握手等待;
2.健康探活: 心跳周期内主动发现服务重启/网络中断,指数退避自动重连;
3.密钥轮换: user_api_key连接在心跳中发现密钥重置后主动重建,消除"首次调用失败
  再自愈"的代价(现值经provider实时获取,与mcp_auth.build_auth_headers共用实现);
4.并发安全: 专属Owner Task独占连接上下文,彻底解除anyio"cancel scope进出
  须同Task"约束——请求经inbox投递由Owner分发执行,结果经Future回传;
5.租户隔离: user_api_key按(server,user)键控独立连接,其余策略全局共享;
6.有界资源: 空闲TTL自动回收,连接数不随历史任务无界增长;
  连接退出时同步回收该租户的密钥快照,用户级资源同样有界。

韧性编排(per server):
- 熔断器: 传输级/超时异常连续达阈值→快速失败;半开探测恢复;
- 背压: per-server信号量限并发,排队超时返回busy;
- 登录失效自愈: 结构化AUTH_EXPIRED→取新凭证重建连接→重试一次(带冷却窗口)。

灰度开关: settings.mcp_pool_enabled=False(默认)时不实例化本注册表,
MCPTool维持任务级MCPClientManager全量路径;回滚=关闭开关。
仅承接streamable_http服务,SSE/stdio服务继续走原路径(混合模式)。
"""
import asyncio
import hashlib
import inspect
import logging
import random
import time
from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Tuple

import anyio

from app.core.config import get_settings

from app.domain.app_config.models.app_config import MCPServerAuthScheme, MCPServerConfig
from app.domain.agents.language import active_language, pick_localized
from app.domain.agents.models.tool_result import ToolResult
from app.domain.agents.tools.mcp import (
    MCPClientManager,
    _is_auth_expired_response,
    _truncate_tool_response,
)
from app.domain.agents.tools.mcp_auth import build_auth_headers
from app.domain.agents.tools.mcp_health import MCPServerHealthTracker
from app.domain.agents.tools.mcp_resilience import (
    CIRCUIT_STATE_GAUGE_VALUE,
    CircuitBreaker,
)

logger = logging.getLogger(__name__)

# 连接层超时(对齐MCPClientManager既有常量语义)
_CONNECT_TIMEOUT = 10     # HTTP传输建立超时(秒)
_INIT_TIMEOUT = 30        # initialize握手超时(秒)
_LIST_TOOLS_TIMEOUT = 15  # list_tools超时(秒)
_PING_TIMEOUT = 5         # 心跳ping超时(秒)
# ensure_servers等待单服务就绪的上限(连接+握手+工具列表的宽松总和)
_READY_WAIT_TIMEOUT = 45
# 启动检查单服务等待预算(秒): 各服务并行探测, 超时即从前台装配中剔除并转入
# 后台启动名单(Owner Task继续建连), 后续轮次命中ready即可用——
# 避免一个不可达服务把首响应拖满45s
_READY_WAIT_TURN_TIMEOUT = 5

# 指标status标签值(与metrics.py注释口径一致)
_STATUS_OK = "ok"
_STATUS_AUTH_EXPIRED = "auth_expired"
_STATUS_TIMEOUT = "timeout"
_STATUS_CIRCUIT_OPEN = "circuit_open"
_STATUS_BUSY = "busy"
_STATUS_ERROR = "error"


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


class MCPConnectionRegistry:
    """进程级连接注册表(每API副本单例): 键控Owner连接并编排熔断/背压/自愈"""

    def __init__(self, session_factory: Callable[[str, Dict[str, Any]], Any] = None) -> None:
        self._session_factory = session_factory or _real_session_factory
        self._configs: Dict[str, MCPServerConfig] = {}
        self._entries: Dict[Tuple[str, str], _ConnectionOwner] = {}
        self._breakers: Dict[str, CircuitBreaker] = {}
        self._semaphores: Dict[str, asyncio.Semaphore] = {}
        self._user_key_providers: Dict[str, Callable[[str], Any]] = {}  # user_id → (server_name→key)获取闭包
        self._service_provider: Optional[Callable[[MCPServerConfig], Any]] = None
        # 令牌快照(ensure_servers时预热,心跳轮换检测用;续期后由下次ensure刷新)
        self._user_key_snapshots: Dict[Tuple[str, str], str] = {}  # (user_id, server_name) → key快照
        self._health = MCPServerHealthTracker()  # E5 per-server健康与延迟(进程内排障视图)
        # 后台启动名单: 启动检查超时/建连失败被前台剔除的服务 → 入列时间(monotonic)。
        # 不入调度, 仅标记"前台已继续启动、连接仍在后台建立"; 就绪/关闭时出列。
        self._background_startups: Dict[Tuple[str, str], float] = {}
        self._lock = asyncio.Lock()

    # ==================== 连接与工具装配 ====================

    async def ensure_servers(
        self,
        configs: Dict[str, MCPServerConfig],
        user_id: Optional[str] = None,
        user_key_provider: Optional[Callable[[str], Any]] = None,
        service_token_provider: Optional[Callable[[MCPServerConfig], Any]] = None,
        wait_timeout: Optional[float] = None,
    ) -> Dict[str, List[Any]]:
        """确保给定服务连接就绪,返回各服务工具列表(已连接即时返回缓存)

        失败隔离: 单服务建连失败仅跳过该服务(对齐MCPClientManager语义),
        不阻断其余服务。

        Args:
            wait_timeout: 单服务等待预算(秒);None时取 _READY_WAIT_TURN_TIMEOUT
                (启动检查5秒), 按需补装路径可传更大值。
        """
        self._configs.update(configs)
        if user_key_provider is not None and user_id:
            self._user_key_providers[user_id] = user_key_provider
        if service_token_provider is not None:
            self._service_provider = service_token_provider
        # 建连前预热用户密钥快照(user_api_key策略首连即携带有效凭证)
        if user_id and user_key_provider is not None:
            for server_name, config in configs.items():
                if config.resolved_auth_scheme == MCPServerAuthScheme.USER_API_KEY:
                    await self.refresh_user_key_snapshot(user_id, server_name)

        results: Dict[str, List[Any]] = {}
        names = list(configs.keys())
        keys = [self._entry_key(name, user_id) for name in names]
        budget = _READY_WAIT_TURN_TIMEOUT if wait_timeout is None else wait_timeout
        # 并行取/建Owner句柄(内部有锁,并发安全): 建连本身由后台Owner Task驱动
        entries = await asyncio.gather(
            *(self._get_or_create(name, user_id) for name in names)
        )
        # 并行等待就绪: 每个服务最多等budget秒, 等待成本从
        # N×预算收敛为 max(预算); 超时服务剔除出本轮装配, 留在后台名单继续建连
        resolved = await asyncio.gather(
            *(
                self._resolve_entry(name, key, entry, budget)
                for name, key, entry in zip(names, keys, entries)
            )
        )
        for server_name, tools in resolved:
            results[server_name] = tools
        return results

    async def _resolve_entry(
        self,
        server_name: str,
        key: Tuple[str, str],
        entry: Optional["_ConnectionOwner"],
        wait_timeout: float,
    ) -> Tuple[str, List[Any]]:
        """等待单服务就绪并返回(服务名, 工具列表); 失败/超时返回空列表

        语义: 启动检查超时/建连失败 → 前台本轮剔除该服务并转入后台启动名单,
        首响应不被拖慢; Owner Task 继续建连, 后续轮次命中ready即可用。
        """
        if entry is None:
            return server_name, []
        try:
            status = await entry.wait_ready(wait_timeout)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            logger.warning(f"MCP connection [{server_name}] wait-for-ready raised an error (skipped this round): {e}")
            self._mark_background_startup(key, server_name, f"等待异常: {e}")
            return server_name, []
        if status != "ready":
            self._mark_background_startup(key, server_name, status)
            return server_name, []
        started = self._background_startups.pop(key, None)
        if started is not None:
            logger.info(
                f"MCP connection [{server_name}] background connection established, "
                f"took {int((time.monotonic() - started) * 1000)}ms, removed from background startup list"
            )
        self._health.record_tools(server_name, len(entry.tools))
        return server_name, entry.tools

    def _mark_background_startup(
        self, key: Tuple[str, str], server_name: str, reason: str
    ) -> None:
        """服务转入后台启动名单(幂等): 仅记录首次入列时间, 用于后台就绪耗时统计"""
        if key in self._background_startups:
            return
        self._background_startups[key] = time.monotonic()
        detail = {
            "timeout": f"no response within {_READY_WAIT_TURN_TIMEOUT}s",
            "failed": "connection failed",
        }.get(reason, reason)
        logger.warning(
            f"MCP connection [{server_name}] startup check not ready ({detail}), "
            "moved to background startup list (foreground continues; connection will be established by background retries with backoff)"
        )

    def background_startups(self) -> List[Dict[str, Any]]:
        """后台启动名单快照(前台已剔除、仍在后台建连的服务;管理端/排障消费)"""
        now = time.monotonic()
        return [
            {
                "server_name": key[0],
                "scope": key[1],
                "elapsed_ms": int((now - started) * 1000),
            }
            for key, started in self._background_startups.items()
        ]

    def has_background_startup(self, user_id: Optional[str] = None) -> bool:
        """判断该租户视角是否仍有服务在后台建连

        Args:
            user_id: 用户标识；None 表示匿名

        Returns:
            bool: 仍有后台建连返回 True
        """
        scope = f"user:{user_id or 'anonymous'}"
        return any(
            key_scope in ("shared", scope)
            for _, key_scope in self._background_startups.keys()
        )

    def _entry_key(self, server_name: str, user_id: Optional[str]) -> Tuple[str, str]:
        """连接键: user_api_key按用户隔离,其余策略全局共享"""
        config = self._configs.get(server_name)
        if config is not None and config.resolved_auth_scheme == MCPServerAuthScheme.USER_API_KEY:
            return (server_name, f"user:{user_id or 'anonymous'}")
        return (server_name, "shared")

    async def _get_or_create(
        self, server_name: str, user_id: Optional[str]
    ) -> Optional[_ConnectionOwner]:
        """取或建Owner连接(配置缺失/Task已结束时重建)"""
        config = self._configs.get(server_name)
        if config is None or not config.url:
            logger.warning(f"MCP connection registry is missing config for service [{server_name}], skipped")
            return None
        key = self._entry_key(server_name, user_id)
        entry = self._entries.get(key)
        if entry is not None and entry.task is not None and not entry.task.done():
            return entry
        async with self._lock:
            entry = self._entries.get(key)
            if entry is None or entry.task is None or entry.task.done():
                entry = _ConnectionOwner(
                    server_name=server_name,
                    server_config=config,
                    session_factory=self._session_factory,
                    on_state_change=self._publish_health,
                    user_key_reader=self._wrap_user_key_reader(user_id, config),
                    # 仅写入健康视图,不动连接健康计数(避免从未连上时计数为负)
                    on_connect_failure=lambda name: self._health.record_connection(name, False),
                )
                self._entries[key] = entry
                entry.bind_on_close(
                    lambda key=key, entry=entry: self._release_entry_resources(key, entry)
                )
                entry.start()
            return entry

    def _release_entry_resources(
        self, key: Tuple[str, str], owner: _ConnectionOwner
    ) -> None:
        """连接退出后的资源回收(Owner Task finally回调,同步无await)

        1.条目出表: 仅当仍是该Owner实例时移除,防误删重建后的新连接
          (回调在Owner自身Task内执行,与事件循环单线程天然互斥);
        2.租户快照: user_api_key连接清理(用户,服务)密钥快照——快照由
          call/ensure路径在连接重建前刷新,回收不影响正确性;
        3.密钥提供器保留: 任务仅在初始化时注册provider,空闲回收后任务
          仍可能再次调用,移除将丢失凭证来源;其体量以平台用户数为上界
          (每用户一条闭包引用,任务初始化时覆盖重注册),无需TTL回收。
        """
        if self._entries.get(key) is not owner:
            return
        del self._entries[key]
        # 后台启动名单出列: 连接已退出(关闭/空闲回收),不再计入"后台建连中"
        self._background_startups.pop(key, None)
        server_name, scope = key
        if scope.startswith("user:"):
            self._user_key_snapshots.pop((scope[len("user:"):], server_name), None)

    def _wrap_user_key_reader(
        self, user_id: Optional[str], config: MCPServerConfig
    ) -> Optional[Callable[[str], Optional[str]]]:
        """构建该连接的用户密钥快照同步读取器(心跳轮换检测消费)"""
        if not user_id:
            return None
        if config.resolved_auth_scheme != MCPServerAuthScheme.USER_API_KEY:
            return None
        if self._user_key_providers.get(user_id) is None:
            return None

        def _snapshot_reader(server_name: str) -> Optional[str]:
            return self._user_key_snapshots.get((user_id, server_name))

        return _snapshot_reader

    async def refresh_user_key_snapshot(self, user_id: str, server_name: str) -> None:
        """刷新用户在某服务的个人密钥快照

        Args:
            user_id: 用户标识
            server_name: MCP 服务名
        """
        provider = self._user_key_providers.get(user_id)
        if provider is None:
            return
        try:
            value = provider(server_name)
            if value is not None:
                if inspect.isawaitable(value):
                    value = await value
                if value:
                    self._user_key_snapshots[(user_id, server_name)] = str(value)
        except Exception as e:
            logger.debug(f"Failed to refresh user MCP key snapshot (user_id={user_id}, server={server_name}): {e}")

    # ==================== 调用编排(熔断/背压/自愈) ====================

    async def call(
        self,
        server_name: str,
        tool_name: str,
        arguments: Dict[str, Any],
        user_id: Optional[str] = None,
    ) -> ToolResult:
        """投递调用请求并等待结果

        Args:
            tool: 工具名
            arguments: 工具参数
            timeout: 等待超时秒数

        Returns:
            Any: 工具调用结果
        """
        # 局部导入: 可观测性为共享横切模块, 避免领域模块顶层依赖prometheus_client
        from app.core.metrics import observe_mcp_circuit_state

        started = time.monotonic()
        config = self._configs.get(server_name)
        if config is None:
            return ToolResult(
                success=False,
                message=pick_localized(
                    f"调用MCP工具[{tool_name}]失败: 服务[{server_name}]未在连接注册表注册",
                    f"Failed to call MCP tool [{tool_name}]: server [{server_name}] is not "
                    f"registered in the connection registry",
                    active_language(),
                ),
            )
        settings = get_settings()
        invoke_timeout = float(config.invoke_timeout or settings.mcp_invoke_timeout_seconds)
        breaker = self._breaker(server_name)

        # 1.熔断快速失败
        if not breaker.allow_request():
            self._observe_invoke(server_name, _STATUS_CIRCUIT_OPEN, started, "熔断中,快速失败")
            return ToolResult(
                success=False,
                message=pick_localized(
                    f"MCP服务[{server_name}]当前熔断中(近期连续失败),已快速失败。"
                    f"请稍后重试或先使用其他服务的工具。",
                    f"MCP server [{server_name}] is currently circuit-broken (repeated recent "
                    f"failures), so the call failed fast. Retry later or use tools from other servers.",
                    active_language(),
                ),
            )

        # 2.刷新用户密钥快照(驱动心跳轮换检测;失败静默)
        if user_id and config.resolved_auth_scheme == MCPServerAuthScheme.USER_API_KEY:
            await self.refresh_user_key_snapshot(user_id, server_name)

        # 3.背压: 并发信号量排队,超时返回busy
        semaphore = self._semaphore(server_name)
        try:
            await asyncio.wait_for(semaphore.acquire(), timeout=invoke_timeout)
        except asyncio.TimeoutError:
            self._observe_invoke(server_name, _STATUS_BUSY, started, "并发已达上限,排队超时")
            return ToolResult(
                success=False,
                message=pick_localized(
                    f"MCP服务[{server_name}]并发已达上限,排队超时,请稍后重试。",
                    f"MCP server [{server_name}] reached its concurrency limit and the queue "
                    f"timed out; retry later.",
                    active_language(),
                ),
            )

        try:
            entry = await self._get_or_create(server_name, user_id)
            if entry is None:
                self._observe_invoke(server_name, _STATUS_ERROR, started, "无法建立连接")
                return ToolResult(
                    success=False,
                    message=pick_localized(
                        f"调用MCP工具[{tool_name}]失败: 服务[{server_name}]无法建立连接",
                        f"Failed to call MCP tool [{tool_name}]: cannot connect to server [{server_name}]",
                        active_language(),
                    ),
                )
            # 4.执行调用(超时仅放弃等待,Owner侧继续执行)
            try:
                result = await entry.call(tool_name, arguments, timeout=invoke_timeout)
            except asyncio.TimeoutError:
                breaker.record_failure()
                self._publish_circuit(server_name, breaker, observe_mcp_circuit_state)
                self._observe_invoke(server_name, _STATUS_TIMEOUT, started, f"调用超时(>{invoke_timeout}s)")
                logger.error(f"Calling MCP tool [{server_name}.{tool_name}] timed out (>{invoke_timeout}s)")
                return ToolResult(
                    success=False,
                    message=pick_localized(
                        f"调用MCP工具[{tool_name}]超时(>{invoke_timeout}s)。"
                        f"此工具可能为异步任务,系统将自动转异步并返回task_id,"
                        f"请用 task_wait(task_id) 等待完成,避免同步阻塞。",
                        f"MCP tool [{tool_name}] timed out (>{invoke_timeout}s). It may be an async "
                        f"task; the system will switch to async and return a task_id. Use "
                        f"task_wait(task_id) to wait for completion instead of blocking.",
                        active_language(),
                    ),
                    data={
                        "_timeout": True,
                        "_tool_name": tool_name,
                        "_arguments": arguments,
                    },
                )
            except asyncio.CancelledError:
                raise
            except Exception as e:
                breaker.record_failure()
                self._publish_circuit(server_name, breaker, observe_mcp_circuit_state)
                self._observe_invoke(server_name, _STATUS_ERROR, started, str(e))
                logger.error(f"Failed to call MCP tool [{server_name}.{tool_name}]: {e}")
                return ToolResult(
                    success=False,
                    message=pick_localized(
                        f"调用MCP工具[{tool_name}]失败: {e}",
                        f"Failed to call MCP tool [{tool_name}]: {e}",
                        active_language(),
                    ),
                )

            # 5.解析结果(文本/图片分离+截断,复用mcp.py单一实现)
            text_parts, images = MCPClientManager._parse_mcp_content(result)
            text_data = "\n".join(text_parts) if text_parts else "工具执行成功"

            # 6.登录失效自愈: 结构化优先识别→新凭证重建→重试一次(冷却窗口)
            if _is_auth_expired_response(text_data):
                healed = await self._heal_auth_and_retry(
                    entry, server_name, tool_name, arguments, user_id, invoke_timeout
                )
                if healed is not None:
                    breaker.record_success()
                    self._publish_circuit(server_name, breaker, observe_mcp_circuit_state)
                    self._observe_invoke(server_name, _STATUS_OK, started)
                    return healed
                self._observe_invoke(server_name, _STATUS_AUTH_EXPIRED, started, "业务系统登录状态已过期")
                return ToolResult(
                    success=False,
                    message=pick_localized(
                        "业务系统登录状态已过期,任务已暂停等待用户重新登录;"
                        "用户重新登录并继续任务后,请重试本工具调用。"
                        f"原始响应: {text_data}",
                        "The business system login has expired; the task is paused waiting for the "
                        "user to log in again. After the user logs in and continues the task, retry "
                        f"this tool call. Original response: {text_data}",
                        active_language(),
                    ),
                    data={
                        "_auth_expired": True,
                        "_server": server_name,
                        "text": text_data,
                    },
                )

            # 7.成功路径(业务isError结果计ok——服务本身健康)
            breaker.record_success()
            self._publish_circuit(server_name, breaker, observe_mcp_circuit_state)
            self._observe_invoke(server_name, _STATUS_OK, started)
            text_data = _truncate_tool_response(text_data)
            if images:
                return ToolResult(success=True, data={"text": text_data, "images": images})
            return ToolResult(success=True, data=text_data)
        finally:
            semaphore.release()

    async def _heal_auth_and_retry(
        self,
        entry: _ConnectionOwner,
        server_name: str,
        tool_name: str,
        arguments: Dict[str, Any],
        user_id: Optional[str],
        invoke_timeout: float,
    ) -> Optional[ToolResult]:
        """登录失效自愈: 刷新凭证快照→重建连接→重试一次

        守卫: 冷却窗口内不重复重建;凭证未变化时重建无意义直接放弃。
        自愈失败返回None(调用方降级为标准登录失效流程)。
        """
        settings = get_settings()
        now = time.monotonic()
        if now - entry.last_heal_at < settings.mcp_auth_heal_cooldown_seconds:
            return None
        entry.last_heal_at = now

        # 刷新用户密钥快照并比对: 无新密钥或指纹未变→密钥链问题,重建无意义
        if user_id:
            await self.refresh_user_key_snapshot(user_id, server_name)
        fresh = self._user_key_snapshots.get((user_id, server_name)) if user_id else None
        if not fresh or _token_fingerprint(fresh) == entry.token_fingerprint:
            logger.warning(
                f"MCP connection [{server_name}] login expired but no new credentials available, following standard expiry flow"
            )
            return None

        logger.info(f"MCP connection [{server_name}] login expired, self-healing rebuild with new credentials")
        try:
            await entry.request_reconnect()
            await asyncio.wait_for(entry.ready.wait(), timeout=_READY_WAIT_TIMEOUT)
        except asyncio.TimeoutError:
            logger.warning(f"MCP connection [{server_name}] self-healing rebuild timed out")
            return None

        try:
            result = await entry.call(tool_name, arguments, timeout=invoke_timeout)
        except Exception as e:
            logger.warning(f"MCP connection [{server_name}] self-healing retry call failed: {e}")
            return None
        text_parts, images = MCPClientManager._parse_mcp_content(result)
        text_data = "\n".join(text_parts) if text_parts else "工具执行成功"
        if _is_auth_expired_response(text_data):
            logger.warning(f"MCP connection [{server_name}] still returns login-expired response after self-healing retry")
            return None
        logger.info(f"MCP login-expiry self-healing succeeded (server={server_name}, tool={tool_name})")
        text_data = _truncate_tool_response(text_data)
        if images:
            return ToolResult(success=True, data={"text": text_data, "images": images})
        return ToolResult(success=True, data=text_data)

    # ==================== 辅助 ====================

    def _breaker(self, server_name: str) -> CircuitBreaker:
        breaker = self._breakers.get(server_name)
        if breaker is None:
            settings = get_settings()
            breaker = CircuitBreaker(
                failure_threshold=settings.mcp_circuit_failure_threshold,
                recovery_seconds=settings.mcp_circuit_recovery_seconds,
            )
            self._breakers[server_name] = breaker
        return breaker

    def _semaphore(self, server_name: str) -> asyncio.Semaphore:
        config = self._configs.get(server_name)
        settings = get_settings()
        limit = (config.max_concurrency if config and config.max_concurrency else None) \
            or settings.mcp_max_concurrency
        semaphore = self._semaphores.get(server_name)
        if semaphore is None:
            semaphore = asyncio.Semaphore(limit)
            self._semaphores[server_name] = semaphore
        return semaphore

    def _observe_invoke(
        self,
        server_name: str,
        status: str,
        started: float,
        message: Optional[str] = None,
    ) -> None:
        """记录一次调用结果: Prometheus指标(跨副本) + 进程内健康快照(E5排障)"""
        from app.core.metrics import observe_mcp_invoke

        seconds = time.monotonic() - started
        observe_mcp_invoke(server_name, status, seconds)
        self._health.record_invoke(server_name, status, seconds, message)

    def _publish_health(self, server_name: str, healthy: bool) -> None:
        from app.core.metrics import mcp_pool_health_updated

        mcp_pool_health_updated(server_name, healthy)
        self._health.record_connection(server_name, healthy)

    def health_snapshot(self, server_names: Optional[List[str]] = None) -> List[Dict[str, Any]]:
        """per-server健康快照(管理端消费;计数为本副本口径,跨副本看Prometheus)

        Args:
            server_names: 需要输出的服务名(通常来自DB配置);None时输出本副本已采集到的服务
        """
        names = list(server_names) if server_names is not None else self._health.known_servers()
        for name in self._health.known_servers():
            if name not in names:
                names.append(name)
        snapshots = []
        for name in names:
            breaker = self._breakers.get(name)
            config = self._configs.get(name)
            snapshots.append(
                self._health.snapshot(
                    name,
                    circuit_state=getattr(breaker, "state", None),
                    registered=name in self._configs,
                    max_concurrency=config.max_concurrency if config else None,
                )
            )
        return snapshots

    @staticmethod
    def _publish_circuit(server_name: str, breaker: CircuitBreaker, observer: Any) -> None:
        observer(server_name, CIRCUIT_STATE_GAUGE_VALUE[breaker.state])

    async def shutdown(self) -> None:
        """关闭全部连接(应用停机时调用;空闲回收由Owner自管,常态无需调用)"""
        entries = list(self._entries.values())
        self._entries.clear()
        for entry in entries:
            try:
                await entry.request_close()
            except Exception as e:
                logger.debug(f"MCP connection [{entry.server_name}] close raised an error (ignored): {e}")


# ---------------------------------------------------------------------------
# 进程级单例(惰性初始化;测试请直接构造MCPConnectionRegistry注入fake工厂)
# ---------------------------------------------------------------------------
_REGISTRY: Optional[MCPConnectionRegistry] = None


def get_mcp_connection_registry() -> MCPConnectionRegistry:
    """获取进程级连接注册表单例"""
    global _REGISTRY
    if _REGISTRY is None:
        _REGISTRY = MCPConnectionRegistry()
        logger.info("MCP connection registry singleton created (P2 connection layer)")
    return _REGISTRY
