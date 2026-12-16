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

"""权限子服务：用户 MCP/A2A 权限读写与运行配置构建。"""
from app.application.errors.exceptions import BadRequestError, NotFoundError
from app.domain.app_config.models.app_config import A2AConfig, MCPConfig
from app.domain.identity.models.user import User, UserRole
from app.domain.ports.runtime.providers import invalidate_user_tool_config
from typing import Dict, List, Optional
from app.application.admin.base import AdminSubService
from app.core.i18n import localized


class PermissionAdminService(AdminSubService):
    """权限子服务：用户 MCP/A2A 权限读写与运行配置构建。"""

    # ==================== 权限管理 ====================

    async def get_user_mcp_permissions(self, user_id: str) -> Dict[str, object]:
        """获取用户已授权的平台MCP服务名列表与个人密钥配置状态

        Args:
            user_id: 用户 ID
        """
        async with self._uow_factory() as uow:
            server_names = await uow.permission.get_user_mcp_permissions(user_id)
            api_keys_configured = await uow.permission.get_user_mcp_api_keys_configured(user_id)
        return {
            "mcp_server_names": server_names,
            "api_keys_configured": api_keys_configured,
        }

    async def set_user_mcp_permissions(
        self,
        user_id: str,
        mcp_server_names: List[str],
        api_keys: Optional[Dict[str, str]] = None,
        keys_only: bool = False,
    ) -> None:
        """设置用户MCP权限(全量覆盖)并增量更新个人密钥(B模式)

        api_keys语义(write-only): 非空值=设置/更新,空串=清除,未出现的键保持不变;
        密钥键必须属于已授权服务列表,防止为未授权服务残留凭证。

        :param keys_only: 平台管理员模式: 不改变授权勾选(忽略mcp_server_names),
            仅更新该用户已授权服务的个人密钥,未授权服务的密钥键静默忽略。

        Args:
            user_id: 用户 ID
            mcp_server_names: MCP 服务端名称列表
            api_keys: API 密钥
            keys_only: 是否仅更新已授权服务的密钥
        """
        async with self._uow_factory() as uow:
            # 校验用户存在
            user = await uow.user.get_by_id(user_id)
            if not user:
                raise NotFoundError(localized("User [{user_id}] not found", user_id=user_id))

            if keys_only:
                # 平台管理员: 授权保持现状,仅处理已授权服务的密钥
                current = await uow.permission.get_user_mcp_permissions(user_id)
                for server_name, key_value in (api_keys or {}).items():
                    if server_name not in current:
                        continue
                    if key_value:
                        await uow.permission.upsert_user_mcp_api_key(
                            user_id, server_name, key_value
                        )
                    else:
                        await uow.permission.delete_user_mcp_api_key(user_id, server_name)
            else:
                # 超管全量模式: 覆盖授权并增量更新密钥
                # 校验MCP服务存在且为platform类型
                for name in mcp_server_names:
                    cfg = await uow.mcp_server.get_by_name(name)
                    if not cfg:
                        raise BadRequestError(localized("MCP service [{name}] not found", name=name))
                    if cfg.category != "platform":
                        raise BadRequestError(localized("MCP service [{name}] is not a platform service, no authorization is needed", name=name))
                await uow.permission.set_user_mcp_permissions(user_id, mcp_server_names)
                # 个人密钥增量更新(仅处理请求中出现的键)
                if api_keys:
                    authorized = set(mcp_server_names)
                    for server_name, key_value in api_keys.items():
                        if server_name not in authorized:
                            raise BadRequestError(
                                localized("MCP service [{server_name}] is not authorized to this user, the key cannot be configured", server_name=server_name)
                            )
                        if key_value:
                            await uow.permission.upsert_user_mcp_api_key(
                                user_id, server_name, key_value
                            )
                        else:
                            await uow.permission.delete_user_mcp_api_key(user_id, server_name)
        # 权限变更仅影响该用户的工具快照
        await invalidate_user_tool_config(user_id)

    async def get_user_a2a_permissions(self, user_id: str) -> List[str]:
        """获取用户已授权的平台A2A服务ID列表

        Args:
            user_id: 用户 ID
        """
        async with self._uow_factory() as uow:
            return await uow.permission.get_user_a2a_permissions(user_id)

    async def set_user_a2a_permissions(self, user_id: str, a2a_server_ids: List[str]) -> None:
        """设置用户A2A权限(全量覆盖)

        Args:
            user_id: 用户 ID
            a2a_server_ids: A2A 服务端 ID 列表
        """
        async with self._uow_factory() as uow:
            user = await uow.user.get_by_id(user_id)
            if not user:
                raise NotFoundError(localized("User [{user_id}] not found", user_id=user_id))
            for sid in a2a_server_ids:
                cfg = await uow.a2a_server.get_by_id(sid)
                if not cfg:
                    raise BadRequestError(localized("A2A service [{sid}] not found", sid=sid))
                if cfg.category != "platform":
                    raise BadRequestError(localized("A2A service [{sid}] is not a platform service, no authorization is needed", sid=sid))
            await uow.permission.set_user_a2a_permissions(user_id, a2a_server_ids)
        # 权限变更仅影响该用户的工具快照
        await invalidate_user_tool_config(user_id)

    # ==================== 用户级配置构建(供AgentService使用) ====================

    async def build_user_mcp_config(self, user: User) -> MCPConfig:
        """构建用户可用的MCP配置(全局配置 + 本人自建)

        超管/管理员: 全部全局MCP + 本人自建(不加载其他用户自建)
        普通用户: 系统MCP全量 + 已授权平台MCP + 本人自建

        Args:
            user: 用户对象
        """
        async with self._uow_factory() as uow:
            all_config = await uow.mcp_server.get_all_as_config()

            # 管理员/超管: 全局配置 + 本人自建
            if user.role in (UserRole.SUPER_ADMIN, UserRole.ADMIN):
                return MCPConfig(mcpServers={
                    name: cfg for name, cfg in all_config.mcpServers.items()
                    if cfg.owner_user_id in (None, user.id)
                })

            # 普通用户: 过滤平台MCP + 本人自建
            permitted_names = await uow.permission.get_user_mcp_permissions(user.id)
            filtered = {}
            for name, cfg in all_config.mcpServers.items():
                if cfg.owner_user_id == user.id:
                    filtered[name] = cfg
                elif cfg.owner_user_id is None and cfg.category == "system":
                    filtered[name] = cfg
                elif (cfg.owner_user_id is None and cfg.category == "platform"
                      and name in permitted_names):
                    filtered[name] = cfg
            return MCPConfig(mcpServers=filtered)

    async def build_user_a2a_config(self, user: User) -> A2AConfig:
        """构建用户可用的A2A配置(全局配置 + 本人自建)

        Args:
            user: 用户对象
        """
        async with self._uow_factory() as uow:
            all_config = await uow.a2a_server.get_all_as_config()

            if user.role in (UserRole.SUPER_ADMIN, UserRole.ADMIN):
                return A2AConfig(a2a_servers=[
                    cfg for cfg in all_config.a2a_servers
                    if cfg.owner_user_id in (None, user.id)
                ])

            permitted_ids = await uow.permission.get_user_a2a_permissions(user.id)
            filtered = []
            for cfg in all_config.a2a_servers:
                if cfg.owner_user_id == user.id:
                    filtered.append(cfg)
                elif cfg.owner_user_id is None and cfg.category == "system":
                    filtered.append(cfg)
                elif (cfg.owner_user_id is None and cfg.category == "platform"
                      and cfg.id in permitted_ids):
                    filtered.append(cfg)
            return A2AConfig(a2a_servers=filtered)
