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

"""MCPTool 工具包门面。

暴露已连接 MCP 服务的工具 schema、摘要与按需补装，保留初始化与统一后端调用分发；
重复轮询提示、异步回退与沙箱附件上传由 MCPToolAsyncMixin 承载。
"""
import logging
import time
from typing import Any, Awaitable, Callable, Dict, List, Optional, TYPE_CHECKING

from app.core.config import get_settings
from app.domain.agents.language import active_language, pick_localized
from app.domain.agents.models.tool_result import ToolResult
from app.domain.agents.tools.base import BaseTool
from app.domain.agents.tools.mcp_runtime.client_manager import MCPClientManager
from app.domain.agents.tools.mcp_runtime.helpers import (
    _MCP_SYNC_TIMEOUT_AUTO_ASYNC,
    _server_tool_prefix,
    build_openai_tool_schemas,
)
from app.domain.agents.tools.mcp_runtime.tool_async import MCPToolAsyncMixin
from app.domain.app_config.models.app_config import MCPConfig, MCPServerConfig, MCPTransport
from app.domain.ports.task.callback import TaskCallbackManager
from app.domain.observability.profiling.poll_stats import PollStatsCollector

if TYPE_CHECKING:
    from app.domain.ports.task.async_handle_registry import IAsyncHandleRegistry

logger = logging.getLogger(__name__)

_PENDING_TOOLS_WAIT_SECONDS = 2.0
_PENDING_TOOLS_WAIT_BUDGET_SECONDS = 6.0


class MCPTool(MCPToolAsyncMixin, BaseTool):
    """MCP工具包，包含所有已配置+已启动的MCP工具

    直接加载模式:
        MCP工具在初始化时全量加载,直接作为LLM可用工具暴露。
        配合工具按需装配机制(base.py的_TOOL_KEYWORD_MAP),
        按步骤描述关键词过滤MCP工具,控制单轮token消耗。

    设计权衡(移除懒加载桥接架构):
        原桥接架构每次MCP调用需search→describe→call三步,
        额外LLM轮次token远大于schema节省量(会话7ae8a99f验证)。
        按步骤过滤已能有效控制token,无需桥接工具间接调用。
        直接加载让LLM一眼看到工具schema,减少调用步骤与认知负担。
    """

    name: str = "mcp"

    def __init__(
        self,
        sandbox=None,
        callback_manager: Optional[TaskCallbackManager] = None,
        session_id: Optional[str] = None,
        user_id: Optional[str] = None,
        user_api_key_provider: Optional[Callable] = None,
        service_token_provider: Optional[Callable] = None,
        async_handle_registry: Optional["IAsyncHandleRegistry"] = None,
        async_completion_notifier: Optional[Callable[[str, dict], Awaitable[None]]] = None,
    ) -> None:
        """构造函数,完成MCP工具包初始化

        Args:
            sandbox: 沙箱实例(用于沙箱路径自动上传)
            callback_manager: 异步任务回调管理器(可选)
                - 已注入: 同步超时自动转异步,后台轮询完成时通知 task_wait
                - None: 同步超时降级为超时引导文本(向后兼容)
            session_id: 会话 ID(批次 26,用于 PollStatsCollector 会话级统计)
                - 已注入: 启用 MCP_POLL_STATS 结构化日志与统计收集
                - None: 不收集统计(向后兼容,不影响核心功能)
            user_id: 用户ID(B模式: 按(用户,服务)注入其个人MCP API Key)
            user_api_key_provider: 用户个人API Key获取函数(异步,接收
                user_id与server_name返回key字符串),由上层注入避免domain层
                直接依赖application层;凭证来源为管理员分配MCP时的统一配置
            service_token_provider: 服务级令牌获取函数(异步,接收MCPServerConfig返回
                client_credentials令牌),供service_account策略服务鉴权,同为上层注入
        """
        super().__init__()
        self._initialized: bool = False
        self._tools = []
        self._manager: MCPClientManager = None
        # 连接池模式(P2): 进程级注册表引用+完整工具名→服务名索引;
        # None=任务级管理器模式(默认,mcp_pool_enabled=False)
        self._pool = None
        self._tool_server_index: Dict[str, str] = {}
        self._sandbox = sandbox
        self._mcp_config: Optional[MCPConfig] = None
        # /异步任务回调管理器(用于同步超时自动转异步)
        self._callback_manager = callback_manager
        # E3白名单扩展: 句柄注册表+进程内完成回流通知器(MCP后台轮询为进程内
        # 完成路径,两者同注入才登记绑定,防挂起后无人唤醒)
        self._async_registry = async_handle_registry
        self._async_completion_notifier = async_completion_notifier
        # 批次 26: 会话 ID 与统计收集器(用于退避机制覆盖率统计)
        self._session_id = session_id
        self._poll_stats = PollStatsCollector.get_or_create(session_id) if session_id else None
        # B模式集成: 用户ID与个人API Key获取函数(供user_api_key策略MCP服务鉴权)
        self._user_id = user_id
        self._user_api_key_provider = user_api_key_provider
        # 服务级令牌获取函数(供service_account策略MCP服务鉴权)
        self._service_token_provider = service_token_provider
        # 按需补装(P2启动检查): 池模式下留存本轮启用服务,
        # 供步骤执行前对慢服务做一次有界补等并合并新就绪工具
        self._pool_servers: Dict[str, MCPServerConfig] = {}
        self._pending_wait_used: float = 0.0
        # 后台异步任务追踪表: task_id -> asyncio.Task(用于会话停止时取消)
        self._background_tasks: Dict[str, "asyncio.Task"] = {}
        # 重复轮询检测,记录最近一次查询类MCP调用的工具名+参数key
        # 参数级:同一工具+同一参数的连续调用计数(精确相同查询)
        self._last_query_key: Optional[str] = None
        self._query_call_count: int = 0
        # 工具级:同一查询类工具的pending结果累计计数(不论参数)
        # 根因会话d71e315f: LLM交替查询status=0/status=1规避参数级检测
        self._last_poll_tool: Optional[str] = None
        self._tool_pending_count: int = 0
        # 连续非pending结果计数,连续2次非pending才认为任务完成并重置工具级计数
        # 避免单次非pending查询(如查status=1已完成任务)误重置计数器
        self._consecutive_non_pending: int = 0
        # 批次 29 新增: 非查询类工具(导出/生成类)的连续失败重试检测
        # 根因会话0e57b5a4: getWarehousingDetailExport 同步重试 32 次无任何系统提示
        self._last_fail_key: Optional[str] = None
        self._non_query_fail_count: int = 0

    async def initialize(self, mcp_config: Optional[MCPConfig] = None) -> None:
        """连接所有已配置的 MCP 服务并加载工具

        Args:
            mcp_config: MCP 服务配置；None 表示使用当前实例已有配置
        """
        if not self._initialized:
            self._mcp_config = mcp_config
            enabled_servers = {
                name: cfg for name, cfg in mcp_config.mcpServers.items()
                if cfg.enabled
            }
            skipped = set(mcp_config.mcpServers.keys()) - set(enabled_servers.keys())
            if skipped:
                logger.info(f"Skipped disabled MCP services: {skipped}")
            filtered_config = MCPConfig(mcpServers=enabled_servers)

            # 鉴权集成: 传递用户个人密钥/服务级令牌获取闭包(供需鉴权策略的MCP服务)。
            # 闭包在连接建立时实时调用(而非初始化时预取快照);密钥被管理员重置后,
            # 登录失效自愈重连复用同一闭包获取新值
            key_provider: Optional[Callable[[str], Any]] = None
            if self._user_api_key_provider and self._user_id:
                user_id, key_fetcher = self._user_id, self._user_api_key_provider

                async def resolve_user_api_key(server_name: str) -> Optional[str]:
                    """解析指定 MCP 服务的用户个人 API Key

                    Args:
                        server_name: MCP 服务名

                    Returns:
                        str | None: 个人 Key；未配置返回 None
                    """
                    return await key_fetcher(user_id, server_name)

                key_provider = resolve_user_api_key

            # 连接池模式分流(P2灰度): 开关开启且全部启用服务为streamable_http时
            # 经进程级注册表复用连接(心跳/重连/熔断/背压/令牌轮换编排);
            # 否则维持任务级MCPClientManager全量路径(混合模式:SSE/stdio不入池)
            use_pool = (
                get_settings().mcp_pool_enabled
                and enabled_servers
                and all(
                    cfg.transport == MCPTransport.STREAMABLE_HTTP
                    for cfg in enabled_servers.values()
                )
            )
            if use_pool:
                # 局部导入防环(mcp_registry单向依赖本模块)
                from app.domain.agents.tools.mcp_runtime.registry import get_mcp_connection_registry

                self._pool = get_mcp_connection_registry()
                self._pool_servers = dict(enabled_servers)
                tools_map = await self._pool.ensure_servers(
                    enabled_servers,
                    user_id=self._user_id,
                    user_key_provider=key_provider,
                    service_token_provider=self._service_token_provider,
                )
                self._tool_server_index = {}
                pool_schemas: List[Dict[str, Any]] = []
                for pool_server_name, pool_tools in tools_map.items():
                    for schema in build_openai_tool_schemas(pool_server_name, pool_tools):
                        pool_schemas.append(schema)
                        self._tool_server_index[schema["function"]["name"]] = pool_server_name
                self._tools = pool_schemas
            else:
                self._manager = MCPClientManager(
                    mcp_config=filtered_config,
                    user_api_key_provider=key_provider,
                    service_token_provider=self._service_token_provider,
                )
                await self._manager.initialize()

                self._tools = await self._manager.get_all_tools()
            self._initialized = True
            logger.info(f"MCP tool direct load complete: {len(self._tools)} tools (pool={use_pool})")

    async def ensure_pending_tools(
        self, wait_seconds: float = _PENDING_TOOLS_WAIT_SECONDS
    ) -> int:
        """按需补装: 对启动检查被剔除的慢服务再等一个窗口并合并新就绪工具

        仅在池模式、且该租户仍有后台启动名单条目时生效; 已就绪连接命中缓存
        零等待, 建连失败的条目立即返回, 真正消耗预算的只有"仍在握手"的服务。
        会话累计等待不超过 _PENDING_TOOLS_WAIT_BUDGET_SECONDS, 防止每步空转。

        Returns:
            本次新增的工具数量(0表示无需补装或仍不可用)
        """
        if not self._initialized or self._pool is None or not self._pool_servers:
            return 0
        if not self._pool.has_background_startup(self._user_id):
            return 0
        # 预算耗尽后仍以0秒调用: 只收割已就绪连接, 不再产生新增等待
        remaining = max(
            0.0, _PENDING_TOOLS_WAIT_BUDGET_SECONDS - self._pending_wait_used
        )

        started = time.monotonic()
        try:
            # 不重传user_key_provider: 避免每步重复预取密钥快照(初始化已注册),
            # 慢服务建连复用已注册的凭证来源
            tools_map = await self._pool.ensure_servers(
                self._pool_servers,
                user_id=self._user_id,
                service_token_provider=self._service_token_provider,
                wait_timeout=min(wait_seconds, remaining),
            )
        finally:
            self._pending_wait_used += time.monotonic() - started

        existing = {schema["function"]["name"] for schema in self._tools}
        added = 0
        for server_name, tools in tools_map.items():
            if not tools:
                continue
            for schema in build_openai_tool_schemas(server_name, tools):
                tool_name = schema["function"]["name"]
                if tool_name in existing:
                    continue
                existing.add(tool_name)
                self._tools.append(schema)
                self._tool_server_index[tool_name] = server_name
                added += 1
        if added:
            logger.info(
                f"MCP on-demand tool loading complete: {added} new tools, "
                f"waited {int((time.monotonic() - started) * 1000)}ms"
            )
        return added

    def get_tools(self, language: Optional[str] = None) -> List[Dict[str, Any]]:
        """获取工具包下的所有工具列表(直接加载,返回全部MCP工具schema)

        Args:
            language: 工作语言；MCP 描述由外部服务提供，不参与本地覆盖
        """
        return self._tools

    def get_tools_summary(self) -> str:
        """获取MCP工具摘要文本(用于Planner系统提示,不含完整schema)

        直接加载模式下返回完整工具名+描述摘要,
        ReAct阶段通过按需装配机制加载匹配步骤的工具schema。
        """
        if not self._tools:
            return ""
        lines = []
        for tool_schema in self._tools:
            fn = tool_schema["function"]
            name = fn["name"]
            # 去除[来源: xxx]后缀,摘要更简洁
            desc = (fn["description"] or "").split("[来源:")[0].strip()
            lines.append(f"  - {name}: {desc}")
        return "可用MCP工具:\n" + "\n".join(lines)

    def has_tool(self, tool_name: str) -> bool:
        """判断 MCP 工具是否存在

        Args:
            tool_name: 工具名

        Returns:
            bool: 存在返回 True
        """
        for tool in self._tools:
            if tool["function"]["name"] == tool_name:
                return True
        return False

    async def _invoke_backend(self, tool_name: str, arguments: Dict[str, Any]) -> ToolResult:
        """统一后端调用分发: 连接池模式走注册表(熔断/背压/自愈编排),否则走任务级管理器

        解析失败语义与MCPClientManager.invoke保持一致(含auto-async回退裸工具名
        路径的既有行为),双模式对上层完全透明。
        """
        if getattr(self, "_pool", None) is None:
            return await self._manager.invoke(tool_name, arguments)
        server_name = getattr(self, "_tool_server_index", {}).get(tool_name)
        if not server_name:
            return ToolResult(
                success=False,
                message=pick_localized(
                    f"调用MCP工具[{tool_name}]失败: 服务器解析MCP工具不存在: {tool_name}",
                    f"Failed to call MCP tool [{tool_name}]: the server-resolved MCP tool does not exist",
                    active_language(),
                ),
            )
        bare_tool_name = tool_name[len(_server_tool_prefix(server_name)) + 1:]
        return await self._pool.call(
            server_name, bare_tool_name, arguments, user_id=self._user_id
        )

    async def invoke(self, tool_name: str, **kwargs) -> ToolResult:
        """调用 MCP 工具

        Args:
            tool_name: 工具名
            arguments: 工具参数

        Returns:
            ToolResult: 调用结果
        """
        # 自动解析沙箱路径(如参数含/home/ubuntu/xxx路径,自动上传到MCP服务)
        kwargs = await self._resolve_sandbox_paths(tool_name, kwargs)
        # 直接调用MCP工具(经统一后端分发:连接池/任务级管理器)
        result = await self._invoke_backend(tool_name, kwargs)
        # 超时检测: MCPClientManager返回_timeout标记时,尝试自动转异步
        if (
            isinstance(result.data, dict)
            and result.data.get("_timeout") is True
            and _MCP_SYNC_TIMEOUT_AUTO_ASYNC
        ):
            timeout_tool = result.data.get("_tool_name", tool_name)
            timeout_args = result.data.get("_arguments", kwargs)
            async_result = await self._auto_fallback_to_async(timeout_tool, timeout_args)
            if async_result is not None:
                return async_result
            # 自动转异步失败(无callback_manager或异常),降级为原超时引导
        # 重复轮询检测:查询类工具的pending状态连续查询时追加退避提示
        self._detect_and_hint_repeated_query(tool_name, kwargs, result)
        # 记录MCP工具调用统计(批次26)
        self._record_invoke_stats(tool_name, result)
        return result

    async def cleanup(self) -> None:
        """清除MCP工具资源"""
        if self._manager:
            await self._manager.cleanup()
