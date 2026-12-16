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

"""MCP 管理子服务：列表、工具探测、凭证校验、增删改与启停。"""
import asyncio
import re
from app.application.admin.models import AdminMCPServerItem
from app.application.errors.exceptions import BadRequestError, NotFoundError
from app.application.identity.token.service import get_mcp_service_token_service
from app.domain.agents.tools.mcp import MCPClientManager
from app.domain.app_config.models.app_config import MCPConfig, MCPServerAuthScheme, MCPServerConfig
from app.domain.ports.runtime.providers import bump_mcp_runtime_version
from app.domain.ports.runtime.providers import invalidate_user_tool_config
from typing import Any, Dict, List, Optional
from app.application.admin.base import AdminSubService, logger
from app.core.i18n import localized


# 管理端MCP工具清单探测总超时(秒): 客户端管理器内部已有预检6s+握手30s保护,
# 此处整体兜底,任何内部环节异常都不允许拖住管理端请求(降级返回timeout)
_MCP_TOOLS_PROBE_TIMEOUT = 10

# 探测成因码→管理端状态(与MCPClientManager/MCP_HEALTH_CAUSE_*同源,不复用中文字面匹配)
_MCP_CAUSE_TO_STATUS = {
    "auth": "auth_required",
    "unreachable": "unreachable",
    "handshake": "handshake_failed",
    "zero_tools": "zero_tools",
}


class MCPAdminService(AdminSubService):
    """MCP 管理子服务：列表、工具探测、凭证校验、增删改与启停。"""

    # ==================== MCP配置管理 ====================

    async def list_mcp_servers(self) -> List[AdminMCPServerItem]:
        """获取全局MCP服务列表(仅基础配置,工具列表通过get_mcp_server_tools懒加载)

        用户自建配置(owner_user_id非空)不进入管理清单,由"服务使用情况"审计视图查看。
        """
        async with self._uow_factory() as uow:
            named_configs = await uow.mcp_server.get_all_named()
            items = []
            for name, cfg in named_configs:
                if cfg.owner_user_id:
                    continue
                authorized_count = 0
                if cfg.category == "platform":
                    authorized_count = len(await uow.permission.get_mcp_authorized_users(name))
                items.append(AdminMCPServerItem(
                    server_name=name,
                    transport=cfg.transport.value,
                    enabled=cfg.enabled,
                    description=cfg.description,
                    url=cfg.url,
                    category=cfg.category,
                    owner_user_id=cfg.owner_user_id,
                    platform_name=cfg.platform_name,
                    tools=[],  # 工具列表懒加载(GET /mcp-servers/{name}/tools)
                    cacheable_tools=cfg.cacheable_tools or [],
                    idempotent_tools=cfg.idempotent_tools or [],
                    invoke_timeout=cfg.invoke_timeout,
                    max_concurrency=cfg.max_concurrency,
                    authorized_user_count=authorized_count,
                ))
        return items

    async def get_mcp_server_tools(
        self, server_name: str, user_api_key: Optional[str] = None
    ) -> Dict[str, Any]:
        """获取指定MCP服务的工具列表(懒加载,前端按需调用)

        连接单个MCP服务获取工具名列表,超时10s。探测与服务的Agent装配启停解耦:
        禁用服务仍可获取工具全集(服务真不可达时走timeout/error降级)。
        user_api_key策略服务需传入当前管理员的个人密钥,否则返回auth_required状态;
        service_account策略服务通过服务级令牌服务自动获取凭证。

        Returns:
            {"tools": [{"name": str, "description": str}], "status": "ok"|"timeout"|"error"|"auth_required"}
        """
        async with self._uow_factory() as uow:
            cfg = await uow.mcp_server.get_by_name(server_name)
        if cfg is None:
            raise NotFoundError(localized("MCP service [{server_name}] not found", server_name=server_name))

        # user_api_key策略依赖管理员个人密钥(探测者须先在业务系统领取并录入)
        if cfg.resolved_auth_scheme == MCPServerAuthScheme.USER_API_KEY and not user_api_key:
            return {"tools": [], "status": "auth_required"}

        # 探测配置强制enabled=True: MCPClientManager.initialize只连接enabled服务,
        # 而管理端查看工具列表属于配置管理诉求,不应受服务启停影响;
        # 鉴权三字段必须透传,否则探测请求头与运行时不一致导致误判401
        mcp_config = MCPConfig(mcpServers={
            server_name: MCPServerConfig(
                transport=cfg.transport,
                enabled=True,
                url=cfg.url,
                requires_auth=cfg.requires_auth,
                auth_scheme=cfg.auth_scheme,
                auth_token_header=cfg.auth_token_header,
                service_auth=cfg.service_auth,
                headers=cfg.headers,
            )
        })

        async def _resolve_probe_key(probe_server_name: str) -> Optional[str]:
            return user_api_key if probe_server_name == server_name else None

        client_manager = MCPClientManager(
            mcp_config=mcp_config,
            user_api_key_provider=_resolve_probe_key,
            service_token_provider=get_mcp_service_token_service().get_valid_token,
        )
        try:
            await asyncio.wait_for(client_manager.initialize(), timeout=_MCP_TOOLS_PROBE_TIMEOUT)
            tools = client_manager.tools
            if server_name in tools:
                # 工具信息含name+description,供前端悬浮提示与白名单配置参考
                return {
                    "tools": [
                        {"name": t.name, "description": (t.description or "").strip()}
                        for t in tools[server_name]
                    ],
                    "status": "ok",
                }
            # E5可观测: ok+tools:[]盲区收口 — 按成因码透传四类可定位状态:
            # auth_required(401/403) / unreachable(不可达或超时) /
            # handshake_failed(握手或工具列表协议失败) / zero_tools(服务端零注册)
            failures = client_manager.get_last_init_failures()
            cause = client_manager.get_last_init_cause(server_name)
            if server_name in failures:
                reason = failures[server_name]
                status = _MCP_CAUSE_TO_STATUS.get(cause) if cause else None
                if status is None:
                    # 兜底: 未采集到成因码(旧调用方)时按文案粗分,保证不丢原因
                    status = "auth_required" if "鉴权拒绝" in reason else "unreachable"
                logger.warning(f"MCP service[{server_name}] probe failed (cause={cause}): {reason}")
                return {"tools": [], "status": status, "error": reason}
            return {"tools": [], "status": "ok"}
        except asyncio.TimeoutError:
            logger.warning(f"get MCP service[{server_name}] tool list timed out (>{_MCP_TOOLS_PROBE_TIMEOUT}s)")
            return {"tools": [], "status": "timeout"}
        except Exception as e:
            logger.warning(f"get MCP service[{server_name}] tool list failed: {e}")
            return {"tools": [], "status": "error", "error": str(e)}
        finally:
            await client_manager.cleanup()

    @staticmethod
    def _validate_service_auth_credentials(config: MCPServerConfig) -> None:
        """service_account策略必须配置完整OAuth2凭证,提前拦截避免运行时静默降级"""
        if config.resolved_auth_scheme != MCPServerAuthScheme.SERVICE_ACCOUNT:
            return
        service_auth = config.service_auth
        if not service_auth or not service_auth.client_id or not service_auth.client_secret:
            raise BadRequestError(
                "The service_account auth policy requires service_auth credentials (client_id and client_secret)"
            )

    async def create_mcp_server(self, config: MCPServerConfig, name: str) -> MCPServerConfig:
        """新增MCP服务配置

        Args:
            config: 配置对象
            name: 名称
        """
        # 服务名是技术标识,会拼入LLM工具名(mcp_{name}_{tool}),含中文等
        # 非法字符会被LLM API以Invalid function name拒绝(会话92f7d1f0实锤);
        # 中文名请填写到描述/平台名称字段
        if not re.fullmatch(r"[a-zA-Z0-9_-]+", name):
            raise BadRequestError(
                "MCP service names may only contain English letters, digits, hyphens and underscores (e.g. qqmap, a-b_c123); put the Chinese name in the description field"
            )
        self._validate_service_auth_credentials(config)
        if config.category == "platform" and not config.platform_name:
            raise BadRequestError("A platform MCP service must specify a platform name")
        async with self._uow_factory() as uow:
            existing = await uow.mcp_server.get_by_name(name)
            if existing:
                raise BadRequestError(localized("MCP service [{name}] already exists", name=name))
            await uow.mcp_server.save(config, name)
        await invalidate_user_tool_config()  # 服务级变更影响所有用户的工具快照
        await bump_mcp_runtime_version()  # 递增运行时版本号,AgentService单例白名单/配置热更新
        return config

    async def update_mcp_server(self, name: str, config: MCPServerConfig) -> MCPServerConfig:
        """更新MCP服务配置

        Args:
            name: 名称
            config: 配置对象
        """
        self._validate_service_auth_credentials(config)
        if config.category == "platform" and not config.platform_name:
            raise BadRequestError("A platform MCP service must specify a platform name")
        async with self._uow_factory() as uow:
            existing = await uow.mcp_server.get_by_name(name)
            if not existing:
                raise NotFoundError(localized("MCP service [{name}] not found", name=name))
            await uow.mcp_server.save(config, name)
        await invalidate_user_tool_config()  # 服务级变更影响所有用户的工具快照
        await bump_mcp_runtime_version()  # 递增运行时版本号,AgentService单例白名单/配置热更新
        return config

    async def delete_mcp_server(self, name: str) -> None:
        """删除MCP服务配置(同时删除关联权限)

        Args:
            name: 名称
        """
        async with self._uow_factory() as uow:
            existing = await uow.mcp_server.get_by_name(name)
            if not existing:
                raise NotFoundError(localized("MCP service [{name}] not found", name=name))
            await uow.mcp_server.delete_by_name(name)
        await invalidate_user_tool_config()  # 服务级变更影响所有用户的工具快照
        await bump_mcp_runtime_version()  # 递增运行时版本号,AgentService单例白名单/配置热更新

    async def set_mcp_server_enabled(self, name: str, enabled: bool) -> MCPServerConfig:
        """启用/禁用MCP服务

        Args:
            name: 名称
            enabled: 是否启用
        """
        async with self._uow_factory() as uow:
            config = await uow.mcp_server.get_by_name(name)
            if not config:
                raise NotFoundError(localized("MCP service [{name}] not found", name=name))
            config.enabled = enabled
            await uow.mcp_server.save(config, name)
        # 启停即改工具装配范围, 失效全量用户快照保证下个任务即时感知
        await invalidate_user_tool_config()
        await bump_mcp_runtime_version()  # 递增运行时版本号,AgentService单例白名单/配置热更新
        return config
