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

"""A2A服务配置PostgreSQL仓库实现(配置落库)"""
import logging
from typing import Optional, List, Tuple

from sqlalchemy import select, delete, func, or_, update

from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.app_config.models.app_config import (
    A2AAuthScheme, A2AServerConfig, A2AConfig, OwnedA2AServerEntry,
)
from app.infrastructure.persistence.a2a.models.a2a_server import A2AServerModel
from app.infrastructure.persistence.identity.models.user import UserModel
from app.infrastructure.security.credential_cipher import (
    decrypt_secret_payload,
    encrypt_secret_payload,
)

logger = logging.getLogger(__name__)


class DBA2AServerRepository:
    """基于PostgreSQL的A2A服务配置仓库实现"""

    def __init__(self, db_session: AsyncSession) -> None:
        self._session = db_session

    async def save(self, config: A2AServerConfig) -> None:
        """保存A2A 服务

        Args:
            config: 参数
        """
        stmt = select(A2AServerModel).where(A2AServerModel.id == config.id)
        result = await self._session.execute(stmt)
        existing = result.scalar_one_or_none()

        if existing:
            existing.base_url = config.base_url
            existing.enabled = config.enabled
            existing.category = config.category
            existing.platform_name = config.platform_name
            existing.auth_scheme = config.auth_scheme.value
            existing.auth_token_header = config.auth_token_header
            # D6: 凭证落库加密(读路径解密, 历史明文读兼容)
            existing.auth_config = encrypt_secret_payload(config.auth_config) or None
        else:
            self._session.add(A2AServerModel(
                id=config.id,
                owner_user_id=config.owner_user_id,
                base_url=config.base_url,
                enabled=config.enabled,
                category=config.category,
                platform_name=config.platform_name,
                auth_scheme=config.auth_scheme.value,
                auth_token_header=config.auth_token_header,
                auth_config=encrypt_secret_payload(config.auth_config) or None,
            ))
        await self._session.flush()

    async def get_by_id(self, server_id: str) -> Optional[A2AServerConfig]:
        """按 ID 查询A2A 服务

        Args:
            server_id: 参数
        """
        stmt = select(A2AServerModel).where(A2AServerModel.id == server_id)
        result = await self._session.execute(stmt)
        model = result.scalar_one_or_none()
        return self._to_config(model) if model else None

    async def get_all(self) -> List[A2AServerConfig]:
        """查询全部A2A 服务
        """
        stmt = select(A2AServerModel).order_by(A2AServerModel.created_at.asc())
        result = await self._session.execute(stmt)
        return [self._to_config(m) for m in result.scalars().all()]

    async def delete_by_id(self, server_id: str) -> None:
        """按 ID 删除A2A 服务

        Args:
            server_id: 参数
        """
        stmt = delete(A2AServerModel).where(A2AServerModel.id == server_id)
        await self._session.execute(stmt)
        await self._session.flush()

    async def get_all_as_config(self) -> A2AConfig:
        """以配置形态读取A2A 服务
        """
        stmt = select(A2AServerModel).order_by(A2AServerModel.created_at.asc())
        result = await self._session.execute(stmt)
        models = result.scalars().all()
        return A2AConfig(a2a_servers=[self._to_config(m) for m in models])

    async def get_global_as_config(self) -> A2AConfig:
        """读取全局配置记录
        """
        stmt = (
            select(A2AServerModel)
            .where(A2AServerModel.owner_user_id.is_(None))
            .order_by(A2AServerModel.created_at.asc())
        )
        result = await self._session.execute(stmt)
        return A2AConfig(a2a_servers=[self._to_config(m) for m in result.scalars().all()])

    async def get_by_owner(self, owner_user_id: str) -> List[A2AServerConfig]:
        """按归属查询A2A 服务

        Args:
            owner_user_id: 归属用户 ID
        """
        stmt = (
            select(A2AServerModel)
            .where(A2AServerModel.owner_user_id == owner_user_id)
            .order_by(A2AServerModel.created_at.asc())
        )
        result = await self._session.execute(stmt)
        return [self._to_config(m) for m in result.scalars().all()]

    async def count_by_owner(self, owner_user_id: str) -> int:
        """按归属统计数量

        Args:
            owner_user_id: 归属用户 ID
        """
        stmt = select(func.count()).select_from(A2AServerModel).where(
            A2AServerModel.owner_user_id == owner_user_id
        )
        result = await self._session.execute(stmt)
        return int(result.scalar_one())

    async def transfer_owner(self, server_id: str, new_owner_user_id: str) -> bool:
        """转移资产归属

        Args:
            server_id: 参数
            new_owner_user_id: 参数
        """
        result = await self._session.execute(
            update(A2AServerModel)
            .where(A2AServerModel.id == server_id)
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
            update(A2AServerModel)
            .where(A2AServerModel.owner_user_id == owner_user_id)
            .values(enabled=False, owner_user_id=new_owner_user_id)
        )
        await self._session.flush()
        return int(result.rowcount or 0)

    async def count_by_owner_grouped(self) -> List[Tuple[str, int]]:
        """按归属分组统计数量
        """
        stmt = (
            select(A2AServerModel.owner_user_id, func.count(A2AServerModel.id))
            .where(A2AServerModel.owner_user_id.is_not(None))
            .group_by(A2AServerModel.owner_user_id)
        )
        rows = (await self._session.execute(stmt)).all()
        return [(owner, int(count)) for owner, count in rows]

    async def count_orphan_owner(self) -> int:
        """统计无归属记录数
        """
        stmt = select(func.count()).select_from(A2AServerModel).where(
            A2AServerModel.owner_user_id.is_not(None),
            A2AServerModel.owner_user_id.not_in(select(UserModel.id)),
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
            select(A2AServerModel.id, A2AServerModel.owner_user_id)
            .where(
                A2AServerModel.owner_user_id.is_not(None),
                A2AServerModel.owner_user_id.not_in(select(UserModel.id)),
            )
            .order_by(A2AServerModel.created_at.asc())
            .limit(limit)
        )
        rows = (await self._session.execute(stmt)).all()
        return [(server_id, owner) for server_id, owner in rows]

    async def get_owned_paginated(
            self,
            offset: int,
            limit: int,
            search: Optional[str] = None,
            owner_user_id: Optional[str] = None,
    ) -> Tuple[List[OwnedA2AServerEntry], int]:
        """按归属分页查询A2A 服务

        Args:
            offset: 偏移量
            limit: 返回数量上限
            search: 参数
            owner_user_id: 归属用户 ID
        """
        base = (
            select(
                A2AServerModel,
                UserModel.username,
                UserModel.display_name,
            )
            .join(UserModel, UserModel.id == A2AServerModel.owner_user_id)
            .where(A2AServerModel.owner_user_id.is_not(None))
        )
        if owner_user_id:
            base = base.where(A2AServerModel.owner_user_id == owner_user_id)
        if search:
            like = f"%{search.strip()}%"
            base = base.where(or_(
                A2AServerModel.id.ilike(like),
                A2AServerModel.base_url.ilike(like),
                UserModel.username.ilike(like),
                UserModel.display_name.ilike(like),
                UserModel.phone.ilike(like),
            ))

        count_stmt = select(func.count()).select_from(base.order_by(None).subquery())
        total = int((await self._session.execute(count_stmt)).scalar_one())
        rows = (await self._session.execute(
            base.order_by(A2AServerModel.created_at.desc()).offset(offset).limit(limit)
        )).all()

        entries = [
            OwnedA2AServerEntry(
                config=self._to_config(model),
                owner_user_id=model.owner_user_id,
                owner_username=username or "",
                owner_display_name=display_name,
            )
            for model, username, display_name in rows
        ]
        return entries, total

    @staticmethod
    def _to_config(model: A2AServerModel) -> A2AServerConfig:
        """ORM模型转领域配置模型"""
        return A2AServerConfig(
            id=model.id,
            base_url=model.base_url,
            enabled=model.enabled,
            category=model.category,
            owner_user_id=model.owner_user_id,
            platform_name=model.platform_name,
            auth_scheme=model.auth_scheme or A2AAuthScheme.NONE,
            auth_token_header=model.auth_token_header,
            auth_config=decrypt_secret_payload(model.auth_config) or {},
        )
