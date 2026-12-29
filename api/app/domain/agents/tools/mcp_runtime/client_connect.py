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

"""MCPClientManager 连接生命周期 Mixin。

负责多服务连接建立（stdio/SSE/streamable HTTP）、鉴权头与凭证刷新、
失败成因记录、健康预检、会话与工具缓存清理。
"""
import asyncio
import logging
import os
from typing import Any, Awaitable, Callable, Dict, List, Optional, TYPE_CHECKING

import anyio
import httpx

from app.core.metrics import observe_mcp_server_health
from app.domain.agents.core.mcp_event_bus import get_mcp_event_bus
from app.domain.agents.tools.mcp_runtime.auth import build_auth_headers, needs_auth_headers
from app.domain.agents.tools.mcp_runtime.helpers import (
    _MCP_CONNECT_TIMEOUT,
    _MCP_HEALTH_CHECK_TIMEOUT,
    _MCP_INIT_TIMEOUT,
    _MCP_LIST_TOOLS_TIMEOUT,
    _MCP_PRECHECK_TIMEOUT,
    MCP_HEALTH_CAUSE_AUTH,
    MCP_HEALTH_CAUSE_HANDSHAKE,
    MCP_HEALTH_CAUSE_NONE,
    MCP_HEALTH_CAUSE_UNKNOWN,
    MCP_HEALTH_CAUSE_UNREACHABLE,
    MCP_HEALTH_CAUSE_ZERO_TOOLS,
)
from app.domain.app_config.models.app_config import (
    MCPServerAuthScheme,
    MCPServerConfig,
    MCPTransport,
)

if TYPE_CHECKING:
    from app.domain.ports.task.async_handle_registry import IAsyncHandleRegistry

from mcp import ClientSession, StdioServerParameters, Tool, stdio_client
from mcp.client.sse import sse_client
from mcp.client.streamable_http import streamablehttp_client

logger = logging.getLogger(__name__)


class MCPClientConnectMixin:
    """MCPClientManager 连接与清理职责"""

    def get_last_init_failures(self) -> Dict[str, str]:
        """返回最近一次initialize的结构化失败明细(服务名→中文原因)副本

        空dict表示全部连接成功;管理端探测据此将"ok+tools:[]"盲区收口为
        unreachable/auth_required/handshake_failed/zero_tools 等可定位状态。
        """
        return dict(self._last_init_failures)

    def get_last_init_cause(self, server_name: str) -> Optional[str]:
        """返回服务最近一次初始化失败的成因码

        Args:
            server_name: MCP 服务名

        Returns:
            str | None: 成因码；未采集返回 None
        """
        return self._last_init_causes.get(server_name)

    @property
    def tools(self) -> Dict[str, List[Tool]]:
        """只读属性，返回缓存的MCP工具参数声明，键就是服务名字，值就是服务对应的工具声明"""
        return self._tools

    def get_active_servers(self) -> List[str]:
        """返回当前已建立会话的服务名(供常驻订阅/健康视图判定连接是否可用)"""
        return list(self._clients.keys())

    async def ping(self, server_name: str) -> bool:
        """探测已建立会话的 MCP 服务连通性

        Args:
            server_name: MCP 服务名

        Returns:
            bool: 可用返回 True
        """
        session = self._clients.get(server_name)
        if session is None:
            return False
        try:
            await session.send_ping()
            return True
        except asyncio.CancelledError:
            raise
        except Exception as e:
            logger.warning(f"MCP session [{server_name}] heartbeat failed: {e}")
            return False

    async def initialize(self) -> None:
        """连接所有已配置的 MCP 服务并加载工具"""
        # 1.检查下是否已经初始化成功
        if self._initialized:
            return

        # 2.记录宿主Task并实时获取动态凭证(provider优先,保证连接使用最新密钥)
        self._owner_task = asyncio.current_task()
        await self._refresh_user_api_keys()
        await self._refresh_service_tokens()

        try:
            # 3.记录日志并连接MCP服务器
            logger.info(f"Loaded {len(self._mcp_config.mcpServers)} MCP servers from config.yaml")
            await self._connect_mcp_servers()
            self._initialized = True
            logger.info("MCP client manager loaded successfully")
        except Exception as e:
            # 4.记录错误信息并直接抛出
            logger.error(f"Failed to load MCP client manager: {str(e)}")
            raise

    async def _refresh_user_api_keys(self) -> None:
        """实时获取全部user_api_key策略服务的个人密钥(初始化前调用)

        单服务获取异常隔离不影响其余服务;获取失败保留旧值(可能仍有效),
        由业务系统401触发自愈重连重新获取。
        """
        if not self._mcp_config or not getattr(self, "_user_api_key_provider", None):
            return
        for server_name, server_config in self._mcp_config.mcpServers.items():
            if server_config.resolved_auth_scheme != MCPServerAuthScheme.USER_API_KEY:
                continue
            try:
                api_key = await self._user_api_key_provider(server_name)
                if api_key:
                    self._user_api_keys[server_name] = api_key
                    logger.debug(f"MCP user key fetched in real time: server={server_name}")
            except Exception as e:
                logger.warning(f"Failed to fetch MCP user key (server={server_name}, keeping old value): {e}")

    async def _refresh_service_tokens(self) -> None:
        """实时获取全部service_account策略服务的令牌(初始化前调用)

        单服务获取异常隔离不影响其余服务;获取失败保留旧值(可能仍有效),
        由业务系统401触发自愈重连重新获取。
        """
        if not self._mcp_config or not self._service_token_provider:
            return
        for server_name, server_config in self._mcp_config.mcpServers.items():
            if server_config.resolved_auth_scheme != MCPServerAuthScheme.SERVICE_ACCOUNT:
                continue
            try:
                token = await self._service_token_provider(server_config)
                if token:
                    self._service_tokens[server_name] = token
                    logger.debug(f"MCP service token fetched in real time: server={server_name}")
            except Exception as e:
                logger.warning(f"Failed to fetch MCP service token (server={server_name}, keeping old value): {e}")

    @staticmethod
    async def _check_server_reachable(
        url: str,
        timeout: float = _MCP_HEALTH_CHECK_TIMEOUT,
        headers: Optional[Dict[str, Any]] = None,
    ) -> Optional[int]:
        """探测MCP服务器可达性,返回HTTP状态码(None=网络不可达)

        返回值语义:
        - None: 连接失败/超时(网络不可达)
        - 401/403: 服务可达但鉴权拒绝——连接握手必然失败,且失败路径伴随
          anyio取消泄漏毒化宿主任务调用方应直接跳过连接
        - 其余状态码/-1: 网络层可达,交由正式连接流程处理

        headers: requires_auth服务的鉴权头(用户凭证)。预检与正式连接必须
        使用同一凭证,否则无token预检对鉴权网关必然401,导致有效令牌用户被误杀。

        SSE端点GET为持续推流,等待完整响应体会挂起至超时,被误判不可达
        (腾讯地图mcp.map.qq.com/sse实锤);stream模式收到响应头即返回状态码,
        不读响应体,长连接(SSE)与普通端点(streamable_http)均适用
        """
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                async with client.stream("GET", url, headers=headers) as response:
                    return response.status_code
        except (httpx.ConnectError, httpx.TimeoutException, httpx.NetworkError):
            return None
        except Exception:
            # 其余异常按"可达但状态未知"处理,交由正式连接判定
            return -1

    @staticmethod
    async def _drain_leaked_cancellations(max_rounds: int = 3) -> None:
        """排干泄漏到当前任务的取消信号(生产cb362859/74f39151根因防御)

        streamablehttp_client对端故障(401鉴权失败/超时)时,其内部anyio
        TaskGroup的取消会逸出到宿主任务: 即使连接层已捕获CancelledError,
        残留取消仍会在宿主后续checkpoint重放击杀runner——且可多次到账
        (74f39151实锤: 单次中和后,清理阶段aclose触发的作用域退出仍重投
        取消,"取消处理被二次中断"仍死亡)。排空策略: 连续yield触发重放并
        经uncancel吸收,直到一轮无取消到账(上限max_rounds防真取消长循环);
        真实停止(用户/跨副本)不依赖取消传播——runner的stop_checker轮询
        停止标记终止,此处吞掉不改变停止语义。
        """
        for _ in range(max_rounds):
            try:
                await asyncio.sleep(0)
            except asyncio.CancelledError:
                current = asyncio.current_task()
                if current is not None and hasattr(current, "uncancel"):
                    current.uncancel()
                    logger.warning("Neutralized cancellation signal leaked into host task during MCP connection (drained)")
                    continue
                raise  # Python<3.11无uncancel,保守传播(由runner取消处理器兜底可见化)

    async def _connect_mcp_servers(self) -> None:
        """根据配置连接所有MCP服务,先并行预检可达性再顺序连接

        并行预检: 多个HTTP可达性检查同时进行,避免串行等待超时。
        顺序连接: AsyncExitStack要求enter_async_context和aclose在同一Task中,
        因此连接操作不能通过asyncio.gather并行(会创建子Task导致anyio cancel scope冲突)。
        """
        if not self._mcp_config or not self._mcp_config.mcpServers:
            return
        # E5: 重置结构化失败明细/成因/工具列表失败(每次initialize重新采集)
        self._last_init_failures = {}
        self._last_init_causes = {}
        self._tools_listing_failures = {}

        # 0.刷新用户密钥快照(预检与正式连接同凭证;初始化外的探测路径同样生效)
        await self._refresh_user_api_keys()

        # 1.并行预检所有HTTP类服务的可达性
        # 预检凭证与正式连接保持一致: 需鉴权策略服务注入对应鉴权头,
        # 防止无token预检对鉴权网关恒401而误杀有效令牌用户(1a38912回归)
        reachability_tasks = {}
        for server_name, server_config in self._mcp_config.mcpServers.items():
            if server_config.url and server_config.transport != MCPTransport.STDIO:
                precheck_headers = (
                    self._build_auth_headers(server_name, server_config)
                    if needs_auth_headers(server_config)
                    else None
                )
                reachability_tasks[server_name] = self._check_server_reachable(
                    server_config.url, headers=precheck_headers
                )

        reachable_results: Dict[str, Any] = {}
        if reachability_tasks:
            try:
                results = await asyncio.wait_for(
                    asyncio.gather(*reachability_tasks.values(), return_exceptions=True),
                    timeout=_MCP_PRECHECK_TIMEOUT,
                )
            except asyncio.TimeoutError:
                # 预检整体超时降级: 未返回的服务按不可达处理,不阻塞初始化与会话主流程
                logger.warning(
                    f"MCP service precheck overall timed out (>{_MCP_PRECHECK_TIMEOUT}s), unfinished services treated as unreachable"
                )
                results = [None] * len(reachability_tasks)
            reachable_results = dict(zip(reachability_tasks.keys(), results))

        # 2.顺序连接可达的服务(AsyncExitStack要求同一Task内连接和清理)
        failed_servers: List[str] = []
        for server_name, server_config in self._mcp_config.mcpServers.items():
            # 跳过预检不可达/鉴权拒绝的HTTP服务
            if server_name in reachable_results:
                result = reachable_results[server_name]
                if isinstance(result, Exception) or result is None:
                    logger.warning(f"MCP server [{server_name}] precheck unreachable, skipping connection")
                    failed_servers.append(server_name)
                    self._record_init_failure(
                        server_name, MCP_HEALTH_CAUSE_UNREACHABLE,
                        "预检不可达(连接被拒/超时/DNS解析失败)",
                    )
                    continue
                if result in (401, 403):
                    # 鉴权拒绝的握手失败伴随anyio取消泄漏(生产cb362859根因),
                    # 直接跳过,不进入连接流程
                    logger.warning(
                        f"MCP server [{server_name}] precheck returned {result} auth rejection, skipping connection "
                        f"(valid credentials required, e.g. SSO user credentials)"
                    )
                    failed_servers.append(server_name)
                    self._record_init_failure(
                        server_name, MCP_HEALTH_CAUSE_AUTH,
                        f"预检返回{result}鉴权拒绝(需有效凭证,如SSO用户凭证)",
                    )
                    continue

            try:
                await self._connect_mcp_server(server_name, server_config)
            except asyncio.CancelledError:
                logger.error(f"Task cancelled while connecting MCP server [{server_name}] (usually service unreachable)")
                failed_servers.append(server_name)
                self._record_init_failure(
                    server_name, MCP_HEALTH_CAUSE_UNREACHABLE,
                    "连接被取消(通常为服务不可达)",
                )
                # 中和anyio取消泄漏: 残留取消会在宿主后续checkpoint重放并击杀
                # 宿主任务,此处排干后继续连接剩余服务器
                await self._drain_leaked_cancellations()
                continue
            except Exception as e:
                cause = self._classify_connect_exception(e)
                logger.error(f"Error connecting MCP server [{server_name}]: {str(e)}")
                failed_servers.append(server_name)
                self._record_init_failure(server_name, cause, f"连接异常: {e}")
                continue

            # E5: 连接成功后再按工具清单状态细分成因——握手后列表失败/零注册/健康
            listing_error = self._tools_listing_failures.get(server_name)
            if listing_error:
                logger.warning(f"MCP server [{server_name}] handshake succeeded but tool listing failed: {listing_error}")
                failed_servers.append(server_name)
                self._record_init_failure(
                    server_name, MCP_HEALTH_CAUSE_HANDSHAKE,
                    f"MCP握手后工具列表获取失败: {listing_error}",
                )
                continue
            if not self._tools.get(server_name):
                logger.warning(
                    f"MCP server [{server_name}] reachable and handshake succeeded, but the server registered 0 tools"
                )
                # 零注册不是连接失败: 不计入failed_servers,但记录成因供管理端与指标区分
                self._record_init_failure(
                    server_name, MCP_HEALTH_CAUSE_ZERO_TOOLS,
                    "服务可达且握手成功,但服务端注册0个工具(需对方系统确认工具注册)",
                )
                continue
            self._record_init_success(server_name)

        # 循环级兜底排干: 末位服务器的泄漏在循环内已无下一个await触发点,
        # 不排干将重放于宿主(runner消息循环)的第一处await(74f39151: 单次
        # 中和后仍有一次重投到账, 多轮排干至静默)
        await self._drain_leaked_cancellations()

        # 3.输出连接汇总日志
        total = len(self._mcp_config.mcpServers)
        succeeded = total - len(failed_servers)
        if failed_servers:
            logger.warning(f"MCP server connection complete: {succeeded}/{total} succeeded, failed: {failed_servers}")
        else:
            logger.info(f"MCP server connection complete: all {succeeded} servers connected successfully")

    def _record_init_failure(self, server_name: str, cause: str, reason: str) -> None:
        """记录单服务探测失败/异常成因(视图明细与指标同源,指标失败不影响业务)

        zero_tools 属"链路成功但服务端空注册",result记为ok,避免与连接失败混算。
        """
        self._last_init_failures[server_name] = reason
        self._last_init_causes[server_name] = cause
        result = "ok" if cause == MCP_HEALTH_CAUSE_ZERO_TOOLS else "failed"
        observe_mcp_server_health(server_name, cause, result)

    def _record_init_success(self, server_name: str) -> None:
        """记录单服务探测健康(连接成功且工具列表非空)"""
        self._last_init_causes[server_name] = MCP_HEALTH_CAUSE_NONE
        observe_mcp_server_health(server_name, MCP_HEALTH_CAUSE_NONE, "ok")

    @staticmethod
    def _classify_connect_exception(error: Exception) -> str:
        """连接异常→成因码(稳定判定依据: 异常类型/异常来源模块/握手超时标记)

        - unreachable: 网络层异常(连接被拒/超时/DNS/OS级错误)
        - handshake:   MCP协议库异常(mcp.*模块)或本模块握手超时标记
        - unknown:     其余异常(配置/参数等,需查日志定位,不与网络故障混归)
        """
        network_errors = (
            ConnectionError,
            TimeoutError,
            OSError,
            httpx.ConnectError,
            httpx.TimeoutException,
            httpx.NetworkError,
        )
        if isinstance(error, network_errors):
            return MCP_HEALTH_CAUSE_UNREACHABLE
        if type(error).__module__.split(".")[0] == "mcp" or "握手" in str(error):
            return MCP_HEALTH_CAUSE_HANDSHAKE
        return MCP_HEALTH_CAUSE_UNKNOWN

    async def _connect_mcp_server(self, server_name: str, server_config: MCPServerConfig) -> None:
        """根据传递的服务名字+服务配置连接到单个MCP服务"""
        try:
            # 1.获取mcp服务的传输协议
            transport = server_config.transport

            # 2.根据不同的传输协议调用不同的方法连接MCP服务器
            if transport == MCPTransport.STDIO:
                await self._connect_stdio_server(server_name, server_config)
            elif transport == MCPTransport.SSE:
                await self._connect_sse_server(server_name, server_config)
            elif transport == MCPTransport.STREAMABLE_HTTP:
                await self._connect_streamable_http_server(server_name, server_config)
            else:
                raise ValueError(f"MCP服务[{server_name}]使用了不支持的传输协议: {transport}")
        except Exception as e:
            # 3.记录日志并抛出异常
            logger.error(f"Error connecting MCP server [{server_name}]: {str(e)}")
            raise

    def _build_auth_headers(
        self, server_name: str, server_config: MCPServerConfig
    ) -> Dict[str, Any]:
        """按鉴权策略构建MCP服务请求头(委托mcp_auth纯函数)

        策略分发: user_api_key注入用户个人密钥; service_account注入服务级
        client_credentials令牌; static_headers/none仅透传配置头。

        Args:
            server_name: MCP服务名(日志定位与密钥快照索引)
            server_config: MCP服务配置

        Returns:
            合并后的请求头字典(原有headers + 按策略注入的鉴权头)
        """
        return build_auth_headers(
            server_name,
            server_config,
            user_api_key=self._user_api_keys.get(server_name),
            service_token=self._service_tokens.get(server_name),
        )

    def _build_message_handler(self, server_name: str) -> Callable[[Any], Awaitable[None]]:
        """构建MCP会话消息处理器: 服务端推送通知转发到进程内事件总线

        仅处理ServerNotification(其他请求/异常消息忽略),总线内部再异步扇出,
        避免阻塞会话接收循环;任何异常都不得影响MCP连接本身。
        """
        async def _handler(message: Any) -> None:
            try:
                get_mcp_event_bus().publish_notification(server_name, message)
            except Exception as e:
                logger.debug(f"Failed to forward MCP notification (ignored): server={server_name}, err={e}")

        return _handler

    async def _connect_stdio_server(self, server_name: str, server_config: MCPServerConfig) -> None:
        """根据服务名字+配置连接stdio服务"""
        # 1.从配置中提取相关命令信息
        command = server_config.command
        args = server_config.args
        env = server_config.env

        # 2.检查command是否存在
        if not command:
            raise ValueError("连接stdio-mcp服务器需要配置command命令")

        # 3.构建stdio连接参数
        server_parameters = StdioServerParameters(
            command=command,
            args=args,
            env={**os.environ, **env},
        )

        try:
            # 4.使用异步上下文管理器创建传输协议
            stdio_transport = await self._exit_stack.enter_async_context(
                stdio_client(server_parameters),
            )
            read_stream, write_stream = stdio_transport

            # 5.根据读取与写入流构建会话(挂载服务端推送通知处理器,供Q4 mcp_event订阅)
            session: ClientSession = await self._exit_stack.enter_async_context(
                ClientSession(
                    read_stream, write_stream,
                    message_handler=self._build_message_handler(server_name),
                ),
            )

            # 6.初始化MCP服务会话（握手超时保护）
            try:
                with anyio.fail_after(_MCP_INIT_TIMEOUT):
                    await session.initialize()
            except TimeoutError:
                raise RuntimeError(f"stdio-mcp服务器[{server_name}]握手超时(>{_MCP_INIT_TIMEOUT}s)")

            # 7.缓存对应的mcp连接客户端
            self._clients[server_name] = session

            # 8.缓存对应mcp服务的工具列表
            await self._cache_mcp_server_tools(server_name, session)
            logger.info(f"Connected to stdio-mcp server successfully: {server_name}")
        except Exception as e:
            # 记录错误日志并直接抛出异常
            logger.error(f"Failed to connect to stdio-mcp server: {str(e)}")
            raise

    async def _connect_sse_server(self, server_name: str, server_config: MCPServerConfig) -> None:
        """根据服务名字+配置连接sse服务"""
        # 1.提取sse服务器的连接url并判断是否存在
        url = server_config.url
        if not url:
            raise ValueError("连接sse-mcp服务器需要配置url")

        # 2.预检：快速检查服务器是否网络可达，避免不可达时anyio任务组抛出CancelledError
        if not await self._check_server_reachable(url):
            raise ConnectionError(f"sse-mcp服务器[{server_name}]不可达: {url}")

        try:
            # 3.按鉴权策略构建请求头(需鉴权策略注入对应凭证头)
            auth_headers = self._build_auth_headers(server_name, server_config)
            # 4.建立sse连接（设置较短连接超时）
            sse_transport = await self._exit_stack.enter_async_context(
                sse_client(url=url, headers=auth_headers, timeout=_MCP_CONNECT_TIMEOUT),
            )
            read_stream, write_stream = sse_transport

            # 4.创建客户端会话(挂载服务端推送通知处理器,供Q4 mcp_event订阅)
            session: ClientSession = await self._exit_stack.enter_async_context(
                ClientSession(
                    read_stream, write_stream,
                    message_handler=self._build_message_handler(server_name),
                ),
            )

            # 5.初始化MCP服务会话（握手超时保护）
            try:
                with anyio.fail_after(_MCP_INIT_TIMEOUT):
                    await session.initialize()
            except TimeoutError:
                raise RuntimeError(f"sse-mcp服务器[{server_name}]握手超时(>{_MCP_INIT_TIMEOUT}s)")

            # 6.缓存对应的mcp连接客户端
            self._clients[server_name] = session

            # 7.缓存对应mcp服务的工具列表
            await self._cache_mcp_server_tools(server_name, session)
            logger.info(f"Connected to sse-mcp server successfully: {server_name}")
        except Exception as e:
            # 8.记录错误日志并直接抛出异常
            logger.error(f"Failed to connect to sse-mcp server: {str(e)}")
            raise

    async def _connect_streamable_http_server(self, server_name: str, server_config: MCPServerConfig) -> None:
        """根据服务名字+配置连接streamable-http服务"""
        # 1.提取streamable-http服务器的连接url并判断是否存在
        url = server_config.url
        if not url:
            raise ValueError("连接streamable-http-mcp服务器需要配置url")

        # 2.预检：快速检查服务器是否网络可达，避免不可达时anyio任务组抛出CancelledError
        if not await self._check_server_reachable(url):
            raise ConnectionError(f"streamable-http-mcp服务器[{server_name}]不可达: {url}")

        try:
            # 3.按鉴权策略构建请求头(需鉴权策略注入对应凭证头)
            auth_headers = self._build_auth_headers(server_name, server_config)
            # 4.连接streamable-http服务（设置较短连接超时）
            streamable_http_transport = await self._exit_stack.enter_async_context(
                streamablehttp_client(url=url, headers=auth_headers, timeout=_MCP_CONNECT_TIMEOUT),
            )

            # 4.streamable-http模型需要解包获取输入与输出流
            if len(streamable_http_transport) == 3:
                read_stream, write_stream, _ = streamable_http_transport
            else:
                read_stream, write_stream = streamable_http_transport

            # 5.创建客户端会话(挂载服务端推送通知处理器,供Q4 mcp_event订阅)
            session: ClientSession = await self._exit_stack.enter_async_context(
                ClientSession(
                    read_stream, write_stream,
                    message_handler=self._build_message_handler(server_name),
                ),
            )

            # 6.初始化MCP服务会话（握手超时保护）
            try:
                with anyio.fail_after(_MCP_INIT_TIMEOUT):
                    await session.initialize()
            except TimeoutError:
                raise RuntimeError(f"streamable-http-mcp服务器[{server_name}]握手超时(>{_MCP_INIT_TIMEOUT}s)")

            # 7.缓存对应的mcp连接客户端
            self._clients[server_name] = session

            # 8.缓存对应mcp服务的工具列表
            await self._cache_mcp_server_tools(server_name, session)
            logger.info(f"Connected to streamable-http-mcp server successfully: {server_name}")
        except Exception as e:
            # 9.记录错误日志并直接抛出异常
            logger.error(f"Failed to connect to streamable-http-mcp server: {str(e)}")
            raise

    async def _cache_mcp_server_tools(self, server_name: str, session: ClientSession) -> None:
        """根据传递的服务名字+会话缓存mcp服务工具列表

        超时时不阻断连接，设置空工具列表允许连接成功（后续可重试获取）。
        """
        try:
            with anyio.fail_after(_MCP_LIST_TOOLS_TIMEOUT):
                tools_response = await session.list_tools()
            tools = tools_response.tools if tools_response else []
            self._tools[server_name] = tools
            # 列表成功: 清掉历史失败标记,空列表才是真正的"服务端零注册"
            self._tools_listing_failures.pop(server_name, None)
            logger.info(f"MCP server [{server_name}] provided {len(tools)} tools")
        except TimeoutError:
            # 超时设置空工具列表，允许连接成功（不阻断整个连接流程）
            logger.warning(f"Timed out fetching tool list for MCP server [{server_name}] (>{_MCP_LIST_TOOLS_TIMEOUT}s), set to empty list")
            self._tools[server_name] = []
            self._tools_listing_failures[server_name] = (
                f"工具列表获取超时(>{_MCP_LIST_TOOLS_TIMEOUT}s)"
            )
        except Exception as e:
            # 记录日志并将缓存设置为空
            logger.error(f"Failed to fetch tool list for MCP server [{server_name}]: {str(e)}")
            self._tools[server_name] = []
            self._tools_listing_failures[server_name] = f"工具列表获取异常: {e}"

    async def cleanup(self) -> None:
        """当退出MCP服务时，清除对应资源

        该方法是幂等的，多次调用不会产生副作用。
        注意：必须在初始化MCP的同一个asyncio Task中调用此方法，
        否则anyio会因cancel scope上下文不匹配而抛出RuntimeError。
        """
        # 幂等检查：如果未初始化则跳过清理
        if not self._initialized:
            return

        try:
            await self._exit_stack.aclose()
            logger.info("MCP client manager cleaned up successfully")
        except RuntimeError as e:
            # 防御性处理：anyio.create_task_group() 在不同任务中退出的已知问题
            if "Attempted to exit cancel scope in a different task" in str(e):
                logger.warning(f"Task context switch warning while cleaning up MCP client manager (can be ignored): {str(e)}")
            else:
                logger.error(f"Failed to clean up MCP client manager: {str(e)}")
        except asyncio.CancelledError:
            # 清理过程被取消(真停止触发或泄漏重投): finally排干后照常收尾,
            # 停止语义由runner持有(与连接路径的吞掉策略一致)
            logger.warning("Cancelled while cleaning up MCP client manager (drained and continuing cleanup)")
        except BaseExceptionGroup as e:
            # BT: anyio TaskGroup退出抛的组异常含CancelledError子异常时为
            # BaseExceptionGroup(不继承Exception, except Exception接不住;
            # 生产74f39151: "unhandled errors in a TaskGroup"后宿主仍被
            # 再取消击杀); 捕获后由finally排干重投取消, 会话不被清理误杀。
            # KeyboardInterrupt/SystemExit不匹配任何分支, 自然传播不吞掉
            logger.error(f"Failed to clean up MCP client manager: {type(e).__name__}: {str(e)}")
        except Exception as e:
            logger.error(f"Failed to clean up MCP client manager: {str(e)}")
        finally:
            # 排干aclose期间anyio作用域退出向宿主重投的取消: 不排空则残留
            # 取消在宿主(runner)下一checkpoint复现, 好会话被"内部取消泄漏"误杀
            try:
                await self._drain_leaked_cancellations()
            except asyncio.CancelledError:
                pass  # 真取消(用户停止)场景: 状态重置仍需完成, 停止语义由runner持有
            # 无论aclose()是否成功，都必须清除缓存并重置状态
            self._clients.clear()
            self._tools.clear()
            self._initialized = False
