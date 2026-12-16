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

"""第三方平台配置仓储 PostgreSQL 实现"""
import logging
from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.identity.models.third_party import IdentityProvider
from app.infrastructure.persistence.identity.models.identity_provider import IdentityProviderModel
from app.infrastructure.security.credential_cipher import (
    CredentialDecryptionError,
    decrypt_secret_value,
    encrypt_secret_value,
)

logger = logging.getLogger(__name__)


class DBIdentityProviderRepository:
    """基于 PostgreSQL 的第三方平台配置仓库"""

    def __init__(self, db_session: AsyncSession) -> None:
        self._session = db_session

    @staticmethod
    def _to_domain(model: IdentityProviderModel) -> IdentityProvider:
        """ORM 转领域模型，解密失败的 secret 置空并记录告警

        Args:
            model: ORM 模型
        """
        secret: Optional[str] = None
        if model.client_secret_cipher:
            try:
                secret = str(decrypt_secret_value(model.client_secret_cipher))
            except CredentialDecryptionError as e:
                logger.error("identity provider secret decrypt failed: code=%s err=%s", model.code, e)
        return model.to_domain(secret)

    async def get_all(self) -> List[IdentityProvider]:
        """查询全部平台配置（含禁用），按 sort_order、code 升序"""
        stmt = select(IdentityProviderModel).order_by(
            IdentityProviderModel.sort_order.asc(), IdentityProviderModel.code.asc(),
        )
        result = await self._session.execute(stmt)
        return [self._to_domain(m) for m in result.scalars().all()]

    async def get_by_code(self, code: str) -> Optional[IdentityProvider]:
        """按平台标识查询配置

        Args:
            code: 平台标识
        """
        stmt = select(IdentityProviderModel).where(IdentityProviderModel.code == code)
        result = await self._session.execute(stmt)
        model = result.scalar_one_or_none()
        return self._to_domain(model) if model else None

    async def get_by_id(self, provider_id: str) -> Optional[IdentityProvider]:
        """按主键查询配置

        Args:
            provider_id: 配置主键
        """
        stmt = select(IdentityProviderModel).where(IdentityProviderModel.id == provider_id)
        result = await self._session.execute(stmt)
        model = result.scalar_one_or_none()
        return self._to_domain(model) if model else None

    async def save(self, provider: IdentityProvider) -> None:
        """新建或更新平台配置（secret 加密落库）

        Args:
            provider: 平台配置
        """
        stmt = select(IdentityProviderModel).where(IdentityProviderModel.id == provider.id)
        result = await self._session.execute(stmt)
        existing = result.scalar_one_or_none()

        if existing:
            existing.code = provider.code
            existing.display_name = provider.display_name
            existing.enabled = provider.enabled
            existing.sort_order = provider.sort_order
            existing.icon_url = provider.icon_url
            existing.client_id = provider.client_id
            if provider.client_secret:
                existing.client_secret_cipher = str(encrypt_secret_value(provider.client_secret))
            existing.updated_at = provider.updated_at
        else:
            self._session.add(IdentityProviderModel(
                id=provider.id,
                code=provider.code,
                display_name=provider.display_name,
                enabled=provider.enabled,
                sort_order=provider.sort_order,
                icon_url=provider.icon_url,
                client_id=provider.client_id,
                client_secret_cipher=str(encrypt_secret_value(provider.client_secret or "")),
                created_at=provider.created_at,
                updated_at=provider.updated_at,
            ))
        await self._session.flush()

    async def delete(self, provider_id: str) -> None:
        """删除平台配置

        Args:
            provider_id: 配置主键
        """
        stmt = select(IdentityProviderModel).where(IdentityProviderModel.id == provider_id)
        result = await self._session.execute(stmt)
        model = result.scalar_one_or_none()
        if model:
            await self._session.delete(model)
            await self._session.flush()
