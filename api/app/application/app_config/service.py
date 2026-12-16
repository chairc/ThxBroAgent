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

"""应用配置应用服务

读写 Agent/MCP/A2A/Auth 配置，并在配置变更后通知运行时缓存失效；
语言模型配置由模型目录服务（`ModelCatalogService`）负责。
"""
import logging
import uuid
from typing import Callable, List, Optional

from app.application.errors.exceptions import NotFoundError
from app.domain.app_config.models.app_config import (
    AppConfig, AgentConfig, MCPConfig, A2AConfig, A2AServerConfig, AuthConfig,
    ListMCPServerItem, ListA2AServerItem,
)
from app.domain.app_config.repositories.app_config_repository import AppConfigRepository
from app.domain.ports.storage.uow import IUnitOfWork
from app.domain.agents.tools.a2a import A2AClientManager
from app.domain.agents.tools.mcp import MCPClientManager
from app.domain.agents.tools.a2a_card_cache import invalidate_agent_cards
from app.domain.ports.runtime.providers import bump_mcp_runtime_version
from app.domain.ports.storage.session_prompt_cache import ISessionPromptCache
from app.domain.ports.runtime.providers import invalidate_user_tool_config
from app.core.i18n import localized

logger = logging.getLogger(__name__)


class AppConfigService:
    """应用配置服务"""

    def __init__(
            self,
            app_config_repository: AppConfigRepository,
            uow_factory: Callable[[], IUnitOfWork],
            prompt_cache: Optional[ISessionPromptCache] = None,
    ) -> None:
        """构造函数，完成应用配置服务的初始化

        Args:
            app_config_repository: 文件配置仓库(LLM/Agent配置仍存文件)
            uow_factory: UoW工厂(MCP/A2A配置从DB读写,必填)
            prompt_cache: 全局缓存(A2A配置变更后失效Agent Card)
        """
        self.app_config_repository = app_config_repository
        self._uow_factory = uow_factory
        self._prompt_cache = prompt_cache

    async def _load_app_config(self) -> AppConfig:
        """加载获取所有的应用配置"""
        return self.app_config_repository.load()

    async def get_agent_config(self) -> AgentConfig:
        """获取Agent通用配置"""
        app_config = await self._load_app_config()
        return app_config.agent_config

    async def update_agent_config(self, agent_config: AgentConfig) -> AgentConfig:
        """根据传递的agent_config更新Agent通用配置

        Args:
            agent_config: 智能体配置
        """
        # 1.获取应用配置
        app_config = await self._load_app_config()

        # 2.调用函数更新app_config
        app_config.agent_config = agent_config
        self.app_config_repository.save(app_config)

        return app_config.agent_config

    async def get_auth_config(self) -> AuthConfig:
        """获取登录方式配置(SSO/手机号密码开关)"""
        app_config = await self._load_app_config()
        return app_config.auth_config

    async def update_auth_config(self, auth_config: AuthConfig) -> AuthConfig:
        """更新登录方式配置(模型校验保证至少启用一种登录方式)

        Args:
            auth_config: 认证配置
        """
        app_config = await self._load_app_config()
        app_config.auth_config = auth_config
        self.app_config_repository.save(app_config)
        return app_config.auth_config

    async def get_mcp_servers(self) -> List[ListMCPServerItem]:
        """获取MCP服务器列表(从DB读取)"""
        mcp_config = await self._load_mcp_config_from_db()

        mcp_servers = []
        mcp_client_manager = MCPClientManager(mcp_config=mcp_config)

        try:
            await mcp_client_manager.initialize()
            tools = mcp_client_manager.tools
            for server_name, server_config in mcp_config.mcpServers.items():
                mcp_servers.append(ListMCPServerItem(
                    server_name=server_name,
                    enabled=server_config.enabled,
                    transport=server_config.transport,
                    tools=[tool.name for tool in tools.get(server_name, [])]
                ))
        finally:
            await mcp_client_manager.cleanup()

        return mcp_servers

    async def _load_mcp_config_from_db(self) -> MCPConfig:
        """从DB加载全局MCP配置(用户自建配置含个人凭证,不进入设置页,DB不可用时抛异常)"""
        async with self._uow_factory() as uow:
            return await uow.mcp_server.get_global_as_config()

    async def _load_a2a_config_from_db(self) -> A2AConfig:
        """从DB加载全局A2A配置(用户自建配置含个人凭证,不进入设置页,DB不可用时抛异常)"""
        async with self._uow_factory() as uow:
            return await uow.a2a_server.get_global_as_config()

    async def _invalidate_a2a_cards(self) -> None:
        """失效A2A Agent Card缓存(失败仅告警,不阻断配置写入)"""
        try:
            await invalidate_agent_cards(self._prompt_cache)
        except Exception as e:
            logger.warning(f"A2A Agent Card cache invalidation error (does not affect config write): {e}")

    async def update_and_create_mcp_servers(self, mcp_config: MCPConfig) -> MCPConfig:
        """根据传递的数据新增或更新MCP配置(写入DB)

        Args:
            mcp_config: MCP 配置
        """
        async with self._uow_factory() as uow:
            for name, server_config in mcp_config.mcpServers.items():
                await uow.mcp_server.save(server_config, name)
        await invalidate_user_tool_config()  # 服务级变更影响所有用户的工具快照
        await bump_mcp_runtime_version()  # 递增运行时版本号,AgentService单例白名单/配置热更新
        return await self._load_mcp_config_from_db()

    async def delete_mcp_server(self, server_name: str) -> MCPConfig:
        """根据名字删除MCP服务(从DB删除)

        Args:
            server_name: 服务端名称
        """
        async with self._uow_factory() as uow:
            existing = await uow.mcp_server.get_by_name(server_name)
            if not existing:
                raise NotFoundError(localized("The MCP service [{server_name}] does not exist, please verify and try again", server_name=server_name))
            await uow.mcp_server.delete_by_name(server_name)
        await invalidate_user_tool_config()  # 服务级变更影响所有用户的工具快照
        await bump_mcp_runtime_version()  # 递增运行时版本号,AgentService单例白名单/配置热更新
        return await self._load_mcp_config_from_db()

    async def set_mcp_server_enabled(self, server_name: str, enabled: bool) -> MCPConfig:
        """更新MCP服务的启用状态(写入DB)

        Args:
            server_name: 服务端名称
            enabled: 是否启用
        """
        async with self._uow_factory() as uow:
            config = await uow.mcp_server.get_by_name(server_name)
            if not config:
                raise NotFoundError(localized("The MCP service [{server_name}] does not exist, please verify and try again", server_name=server_name))
            config.enabled = enabled
            await uow.mcp_server.save(config, server_name)
        # 启停即改工具装配范围, 失效全量用户快照保证下个任务即时感知
        await invalidate_user_tool_config()
        await bump_mcp_runtime_version()  # 递增运行时版本号,AgentService单例白名单/配置热更新
        return await self._load_mcp_config_from_db()

    async def create_a2a_server(self, base_url: str) -> A2AConfig:
        """根据传递的配置新增a2a服务器(写入DB)

        Args:
            base_url: 基础 URL
        """
        a2a_server_config = A2AServerConfig(
            id=str(uuid.uuid4()),
            base_url=base_url,
            enabled=True,
        )
        async with self._uow_factory() as uow:
            await uow.a2a_server.save(a2a_server_config)
        await self._invalidate_a2a_cards()  # 新增服务立即可被会话发现
        await invalidate_user_tool_config()  # 服务级变更影响所有用户的工具快照
        await bump_mcp_runtime_version()  # 递增运行时版本号,AgentService单例白名单/配置热更新
        return await self._load_a2a_config_from_db()

    async def get_a2a_servers(self) -> List[ListA2AServerItem]:
        """获取A2A服务列表(从DB读取)"""
        a2a_config = await self._load_a2a_config_from_db()

        a2a_servers = []
        a2a_client_manager = A2AClientManager(a2a_config)

        try:
            # 1.初始化a2a客户端管理器
            await a2a_client_manager.initialize()

            # 2.获取Agent卡片列表
            agent_cards = a2a_client_manager.agent_cards

            # 3.组装响应结构
            for server_id, agent_card in agent_cards.items():
                a2a_servers.append(ListA2AServerItem(
                    id=server_id,
                    name=agent_card.get("name", ""),
                    description=agent_card.get("description", ""),
                    input_modes=agent_card.get("defaultInputModes", []),
                    output_modes=agent_card.get("defaultOutputModes", []),
                    streaming=agent_card.get("capabilities", {}).get("streaming", False),
                    push_notifications=agent_card.get("capabilities", {}).get("push_notifications", False),
                    enabled=agent_card.get("enabled", False),
                ))
        finally:
            # 4.清除客户端管理器资源
            await a2a_client_manager.cleanup()

        return a2a_servers

    async def set_a2a_server_enabled(self, a2a_id: str, enabled: bool) -> A2AConfig:
        """根据传递的id+enabled更新服务启用状态(写入DB)

        Args:
            a2a_id: A2A 服务端 ID
            enabled: 是否启用
        """
        async with self._uow_factory() as uow:
            config = await uow.a2a_server.get_by_id(a2a_id)
            if not config:
                raise NotFoundError(localized("The A2A service [{a2a_id}] does not exist, please verify and try again", a2a_id=a2a_id))
            config.enabled = enabled
            await uow.a2a_server.save(config)
        # 启停即改工具装配范围, 失效全量用户快照保证下个任务即时感知
        await self._invalidate_a2a_cards()
        await invalidate_user_tool_config()
        await bump_mcp_runtime_version()  # 递增运行时版本号,AgentService单例白名单/配置热更新
        return await self._load_a2a_config_from_db()

    async def delete_a2a_server(self, a2a_id: str) -> A2AConfig:
        """根据传递的id删除指定的a2a服务(从DB删除)

        Args:
            a2a_id: A2A 服务端 ID
        """
        async with self._uow_factory() as uow:
            existing = await uow.a2a_server.get_by_id(a2a_id)
            if not existing:
                raise NotFoundError(localized("The A2A service [{a2a_id}] does not exist, please verify and try again", a2a_id=a2a_id))
            await uow.a2a_server.delete_by_id(a2a_id)
        await self._invalidate_a2a_cards()  # 删除后立即从会话侧卡片列表移除
        await invalidate_user_tool_config()  # 服务级变更影响所有用户的工具快照
        await bump_mcp_runtime_version()  # 递增运行时版本号,AgentService单例白名单/配置热更新
        return await self._load_a2a_config_from_db()