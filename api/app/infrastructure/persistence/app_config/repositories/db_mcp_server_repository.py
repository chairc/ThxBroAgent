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

"""MCP服务配置PostgreSQL仓库实现(配置落库)"""
import logging
from typing import Optional, List, Tuple

from sqlalchemy import select, delete, func, or_, update

from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.app_config.models.app_config import (
    MCPServerAuthScheme,
    MCPServerConfig,
    MCPConfig,
    OwnedMCPServerEntry,
    MCPServiceAuthConfig,
    MCPTransport,
)
from app.infrastructure.persistence.app_config.models.mcp_server import MCPServerModel
from app.infrastructure.persistence.identity.models.user import UserModel
from app.infrastructure.security.credential_cipher import (
    decrypt_secret_payload,
    encrypt_secret_payload,
)

logger = logging.getLogger(__name__)


class DBMCPServerRepository:
    """基于PostgreSQL的MCP服务配置仓库实现"""

    def __init__(self, db_session: AsyncSession) -> None:
        self._session = db_session

    async def save(self, config: MCPServerConfig, name: str) -> None:
        """保存MCP 服务

        Args:
            config: 参数
            name: 名称
        """
        stmt = select(MCPServerModel).where(MCPServerModel.name == name)
        result = await self._session.execute(stmt)
        existing = result.scalar_one_or_none()

        if existing:
            existing.transport = config.transport.value
            existing.enabled = config.enabled
            existing.description = config.description
            existing.env = config.env
            existing.requires_auth = config.requires_auth
            existing.auth_scheme = config.auth_scheme.value
            existing.auth_token_header = config.auth_token_header
            existing.service_auth = (
                config.service_auth.model_dump() if config.service_auth else None
            )
            existing.command = config.command
            existing.args = config.args
            existing.url = config.url
            # D6: 凭证落库加密(读路径解密, 历史明文读兼容)
            existing.headers = encrypt_secret_payload(config.headers)
            existing.category = config.category
            existing.platform_name = config.platform_name
            existing.cacheable_tools = config.cacheable_tools
            existing.idempotent_tools = config.idempotent_tools
            existing.invoke_timeout = config.invoke_timeout
            existing.max_concurrency = config.max_concurrency
        else:
            self._session.add(MCPServerModel(
                name=name,
                owner_user_id=config.owner_user_id,
                transport=config.transport.value,
                enabled=config.enabled,
                description=config.description,
                env=config.env,
                requires_auth=config.requires_auth,
                auth_scheme=config.auth_scheme.value,
                auth_token_header=config.auth_token_header,
                service_auth=(
                    config.service_auth.model_dump() if config.service_auth else None
                ),
                command=config.command,
                args=config.args,
                url=config.url,
                headers=encrypt_secret_payload(config.headers),
                category=config.category,
                platform_name=config.platform_name,
                cacheable_tools=config.cacheable_tools,
                idempotent_tools=config.idempotent_tools,
                invoke_timeout=config.invoke_timeout,
                max_concurrency=config.max_concurrency,
            ))
        await self._session.flush()

    async def get_by_name(self, name: str) -> Optional[MCPServerConfig]:
        """按名称查询MCP 服务

        Args:
            name: 名称
        """
        stmt = select(MCPServerModel).where(MCPServerModel.name == name)
        result = await self._session.execute(stmt)
        model = result.scalar_one_or_none()
        return self._to_config(model) if model else None

    async def get_all(self) -> List[MCPServerConfig]:
        """查询全部MCP 服务
        """
        stmt = select(MCPServerModel).order_by(MCPServerModel.created_at.asc())
        result = await self._session.execute(stmt)
        return [self._to_config(m) for m in result.scalars().all()]

    async def get_all_named(self) -> List[Tuple[str, MCPServerConfig]]:
        """按名称查询全部MCP 服务
        """
        stmt = select(MCPServerModel).order_by(MCPServerModel.created_at.asc())
        result = await self._session.execute(stmt)
        return [(m.name, self._to_config(m)) for m in result.scalars().all()]

    async def delete_by_name(self, name: str) -> None:
        """按名称删除MCP 服务

        Args:
            name: 名称
        """
        stmt = delete(MCPServerModel).where(MCPServerModel.name == name)
        await self._session.execute(stmt)
        await self._session.flush()

    async def get_all_as_config(self) -> MCPConfig:
        """以配置形态读取MCP 服务
        """
        stmt = select(MCPServerModel).order_by(MCPServerModel.created_at.asc())
        result = await self._session.execute(stmt)
        models = result.scalars().all()
        mcp_servers_dict = {m.name: self._to_config(m) for m in models}
        return MCPConfig(mcpServers=mcp_servers_dict)

    async def get_global_as_config(self) -> MCPConfig:
        """读取全局配置记录
        """
        stmt = (
            select(MCPServerModel)
            .where(MCPServerModel.owner_user_id.is_(None))
            .order_by(MCPServerModel.created_at.asc())
        )
        result = await self._session.execute(stmt)
        return MCPConfig(mcpServers={m.name: self._to_config(m) for m in result.scalars().all()})

    async def get_by_owner(self, owner_user_id: str) -> List[Tuple[str, MCPServerConfig]]:
        """按归属查询MCP 服务

        Args:
            owner_user_id: 归属用户 ID
        """
        stmt = (
            select(MCPServerModel)
            .where(MCPServerModel.owner_user_id == owner_user_id)
            .order_by(MCPServerModel.created_at.asc())
        )
        result = await self._session.execute(stmt)
        return [(m.name, self._to_config(m)) for m in result.scalars().all()]

    async def count_by_owner(self, owner_user_id: str) -> int:
        """按归属统计数量

        Args:
            owner_user_id: 归属用户 ID
        """
        stmt = select(func.count()).select_from(MCPServerModel).where(
            MCPServerModel.owner_user_id == owner_user_id
        )
        result = await self._session.execute(stmt)
        return int(result.scalar_one())

    async def transfer_owner(self, name: str, new_owner_user_id: str) -> bool:
        """转移资产归属

        Args:
            name: 名称
            new_owner_user_id: 参数
        """
        result = await self._session.execute(
            update(MCPServerModel)
            .where(MCPServerModel.name == name)
            .values(owner_user_id=new_owner_user_id)
        )
        await self._session.flush()
        return bool(result.rowcount)

    async def archive_and_transfer_by_owner(
            self, owner_user_id: str, new_owner_user_id: str,
    ) -> int:
        """按归属归档并转移资产

        Args:
            owner_user_id: 归属用户 ID
            new_owner_user_id: 参数
        """
        result = await self._session.execute(
            update(MCPServerModel)
            .where(MCPServerModel.owner_user_id == owner_user_id)
            .values(enabled=False, owner_user_id=new_owner_user_id)
        )
        await self._session.flush()
        return int(result.rowcount or 0)

    async def count_by_owner_grouped(self) -> List[Tuple[str, int]]:
        """按归属分组统计数量
        """
        stmt = (
            select(MCPServerModel.owner_user_id, func.count(MCPServerModel.name))
            .where(MCPServerModel.owner_user_id.is_not(None))
            .group_by(MCPServerModel.owner_user_id)
        )
        rows = (await self._session.execute(stmt)).all()
        return [(owner, int(count)) for owner, count in rows]

    async def count_orphan_owner(self) -> int:
        """统计无归属记录数
        """
        stmt = select(func.count()).select_from(MCPServerModel).where(
            MCPServerModel.owner_user_id.is_not(None),
            MCPServerModel.owner_user_id.not_in(select(UserModel.id)),
        )
        result = await self._session.execute(stmt)
        return int(result.scalar_one())

    async def list_orphan_owner_sample(
            self, limit: int = 20,
    ) -> List[Tuple[str, Optional[str]]]:
        """抽样列出无归属资产

        Args:
            limit: 返回数量上限
        """
        stmt = (
            select(MCPServerModel.name, MCPServerModel.owner_user_id)
            .where(
                MCPServerModel.owner_user_id.is_not(None),
                MCPServerModel.owner_user_id.not_in(select(UserModel.id)),
            )
            .order_by(MCPServerModel.created_at.asc())
            .limit(limit)
        )
        rows = (await self._session.execute(stmt)).all()
        return [(name, owner) for name, owner in rows]

    async def get_owned_paginated(
            self,
            offset: int,
            limit: int,
            search: Optional[str] = None,
            owner_user_id: Optional[str] = None,
    ) -> Tuple[List[OwnedMCPServerEntry], int]:
        """按归属分页查询MCP 服务

        Args:
            offset: 偏移量
            limit: 返回数量上限
            search: 参数
            owner_user_id: 归属用户 ID
        """
        base = (
            select(
                MCPServerModel,
                UserModel.username,
                UserModel.display_name,
            )
            .join(UserModel, UserModel.id == MCPServerModel.owner_user_id)
            .where(MCPServerModel.owner_user_id.is_not(None))
        )
        if owner_user_id:
            base = base.where(MCPServerModel.owner_user_id == owner_user_id)
        if search:
            like = f"%{search.strip()}%"
            base = base.where(or_(
                MCPServerModel.name.ilike(like),
                UserModel.username.ilike(like),
                UserModel.display_name.ilike(like),
                UserModel.phone.ilike(like),
            ))

        count_stmt = select(func.count()).select_from(base.order_by(None).subquery())
        total = int((await self._session.execute(count_stmt)).scalar_one())
        rows = (await self._session.execute(
            base.order_by(MCPServerModel.created_at.desc()).offset(offset).limit(limit)
        )).all()

        entries = [
            OwnedMCPServerEntry(
                server_name=model.name,
                config=self._to_config(model),
                owner_user_id=model.owner_user_id,
                owner_username=username or "",
                owner_display_name=display_name,
            )
            for model, username, display_name in rows
        ]
        return entries, total

    @staticmethod
    def _to_config(model: MCPServerModel) -> MCPServerConfig:
        """ORM模型转领域配置模型"""
        try:
            auth_scheme = MCPServerAuthScheme(model.auth_scheme or MCPServerAuthScheme.NONE)
        except ValueError:
            logger.warning(
                f"MCP server [{model.name}] has unknown auth scheme [{model.auth_scheme}], falling back to none"
            )
            auth_scheme = MCPServerAuthScheme.NONE
        return MCPServerConfig(
            transport=MCPTransport(model.transport),
            enabled=model.enabled,
            description=model.description,
            env=model.env,
            requires_auth=model.requires_auth,
            auth_scheme=auth_scheme,
            auth_token_header=model.auth_token_header,
            service_auth=(
                MCPServiceAuthConfig(**model.service_auth) if model.service_auth else None
            ),
            command=model.command,
            args=model.args,
            url=model.url,
            headers=decrypt_secret_payload(model.headers),
            category=model.category,
            owner_user_id=model.owner_user_id,
            platform_name=model.platform_name,
            cacheable_tools=model.cacheable_tools or [],
            idempotent_tools=model.idempotent_tools or [],
            invoke_timeout=model.invoke_timeout,
            max_concurrency=model.max_concurrency,
        )
