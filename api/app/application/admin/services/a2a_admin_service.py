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

"""A2A 管理子服务：列表与卡片元数据、卡片失效、增删改与启停。"""
import asyncio
from app.application.admin.models import AdminA2AServerItem
from app.application.errors.exceptions import BadRequestError, NotFoundError
from app.domain.agents.tools.a2a import A2AClientManager
from app.domain.agents.tools.a2a_auth import a2a_auth_block_reason
from app.domain.agents.tools.a2a_card_cache import invalidate_agent_cards
from app.domain.app_config.models.app_config import A2AConfig, A2AServerConfig
from app.domain.ports.runtime.providers import bump_mcp_runtime_version
from app.domain.ports.runtime.providers import invalidate_user_tool_config
from typing import Any, Dict, List
from app.application.admin.base import AdminSubService, logger
from app.core.i18n import localized


# 管理端展示Agent Card名称/描述的拉取超时(秒): 仅用于列表可读性,
# 单服务超时由卡片拉取参数控制,整体超时兜底防止不可达服务拖慢列表
_A2A_CARD_METADATA_TIMEOUT = 2.0


class A2AAdminService(AdminSubService):
    """A2A 管理子服务：列表与卡片元数据、卡片失效、增删改与启停。"""

    # ==================== A2A配置管理 ====================

    async def list_a2a_servers(self) -> List[AdminA2AServerItem]:
        """获取A2A服务列表

        name/description来自Agent Card,属于展示性元数据: 拉取失败时回退为服务ID,
        不因远端不可达导致整个列表失败。
        """
        async with self._uow_factory() as uow:
            # 用户自建配置不进入管理清单,由"服务使用情况"审计视图查看
            configs = [
                cfg for cfg in await uow.a2a_server.get_all() if not cfg.owner_user_id
            ]
            authorized_counts: Dict[str, int] = {}
            for cfg in configs:
                if cfg.category == "platform":
                    authorized_counts[cfg.id] = len(
                        await uow.permission.get_a2a_authorized_users(cfg.id)
                    )
        cards = await self._load_a2a_card_metadata(configs)
        items = []
        for cfg in configs:
            card = cards.get(cfg.id) or {}
            card_name = card.get("name")
            card_description = card.get("description")
            items.append(AdminA2AServerItem(
                id=cfg.id,
                base_url=cfg.base_url,
                enabled=cfg.enabled,
                category=cfg.category,
                owner_user_id=cfg.owner_user_id,
                platform_name=cfg.platform_name,
                name=str(card_name) if card_name else cfg.id,
                description=str(card_description) if card_description else None,
                authorized_user_count=authorized_counts.get(cfg.id, 0),
                auth_scheme=cfg.auth_scheme.value,
                auth_configured=a2a_auth_block_reason(cfg) is None,
                auth_token_header=cfg.auth_token_header,
            ))
        return items

    async def _load_a2a_card_metadata(
            self, configs: List[A2AServerConfig],
    ) -> Dict[str, Dict[str, Any]]:
        """并发拉取Agent Card元数据(不读写全局卡片缓存,避免污染会话侧缓存)"""
        if not configs:
            return {}
        manager = A2AClientManager(A2AConfig(a2a_servers=configs), prompt_cache=None)
        try:
            await asyncio.wait_for(
                manager.initialize(card_timeout_seconds=_A2A_CARD_METADATA_TIMEOUT),
                timeout=_A2A_CARD_METADATA_TIMEOUT + 1,
            )
            return dict(manager.agent_cards)
        except Exception as e:
            logger.warning(f"admin failed to fetch A2A Agent Card metadata (falling back to service ID): {e}")
            return {}
        finally:
            await manager.cleanup()

    async def _invalidate_a2a_cards(self) -> None:
        """失效A2A Agent Card缓存(单一入口,L1+Redis;失败仅告警)"""
        try:
            invalidated = await invalidate_agent_cards(self._prompt_cache)
            if not invalidated:
                logger.warning(
                    "A2A card cache not enabled or invalidation failed, alert recorded;"
                    " multi-replica scenario will auto-recover after L1 converges TTL"
                )
        except Exception as e:
            # 兜底: 缓存失效任何异常都不允许影响配置写入结果
            logger.warning(f"A2A Agent Card cache invalidation error (does not affect config write): {e}")

    async def create_a2a_server(self, config: A2AServerConfig) -> A2AServerConfig:
        """新增A2A服务配置

        Args:
            config: 配置对象
        """
        if config.category == "platform" and not config.platform_name:
            raise BadRequestError("A platform A2A service must specify a platform name")
        async with self._uow_factory() as uow:
            await uow.a2a_server.save(config)
        await self._invalidate_a2a_cards()  # 新增服务立即可被会话发现
        await invalidate_user_tool_config()  # 服务级变更影响所有用户的工具快照
        await bump_mcp_runtime_version()  # 递增运行时版本号,AgentService单例白名单/配置热更新
        return config

    async def update_a2a_server(
        self, server_id: str, config: A2AServerConfig, auth_provided: bool = True,
    ) -> A2AServerConfig:
        """更新A2A服务配置

        Args:
            auth_provided: 请求是否显式携带鉴权字段;False时保持库中原值,
                避免仅改分类/URL的局部更新误清空凭证导致委派被拦截。
        """
        config.id = server_id
        if config.category == "platform" and not config.platform_name:
            raise BadRequestError("A platform A2A service must specify a platform name")
        async with self._uow_factory() as uow:
            existing = await uow.a2a_server.get_by_id(server_id)
            if not existing:
                raise NotFoundError(localized("A2A service [{server_id}] not found", server_id=server_id))
            if not auth_provided:
                config.auth_scheme = existing.auth_scheme
                config.auth_token_header = existing.auth_token_header
                config.auth_config = existing.auth_config
            await uow.a2a_server.save(config)
        await self._invalidate_a2a_cards()  # URL/鉴权/元数据变更后刷新卡片
        await invalidate_user_tool_config()  # 服务级变更影响所有用户的工具快照
        await bump_mcp_runtime_version()  # 递增运行时版本号,AgentService单例白名单/配置热更新
        return config

    async def delete_a2a_server(self, server_id: str) -> None:
        """删除A2A服务配置

        Args:
            server_id: 服务端 ID
        """
        async with self._uow_factory() as uow:
            existing = await uow.a2a_server.get_by_id(server_id)
            if not existing:
                raise NotFoundError(localized("A2A service [{server_id}] not found", server_id=server_id))
            await uow.a2a_server.delete_by_id(server_id)
        await self._invalidate_a2a_cards()  # 删除后立即从会话侧卡片列表移除
        await invalidate_user_tool_config()  # 服务级变更影响所有用户的工具快照
        await bump_mcp_runtime_version()  # 递增运行时版本号,AgentService单例白名单/配置热更新

    async def set_a2a_server_enabled(self, server_id: str, enabled: bool) -> A2AServerConfig:
        """启用/禁用A2A服务

        Args:
            server_id: 服务端 ID
            enabled: 是否启用
        """
        async with self._uow_factory() as uow:
            config = await uow.a2a_server.get_by_id(server_id)
            if not config:
                raise NotFoundError(localized("A2A service [{server_id}] not found", server_id=server_id))
            config.enabled = enabled
            await uow.a2a_server.save(config)
        await self._invalidate_a2a_cards()  # 启停状态回写到卡片,需同步刷新
        await invalidate_user_tool_config()  # 服务级变更影响所有用户的工具快照
        await bump_mcp_runtime_version()  # 递增运行时版本号,AgentService单例白名单/配置热更新
        return config
