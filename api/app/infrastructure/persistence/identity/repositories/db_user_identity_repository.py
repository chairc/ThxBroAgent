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

"""用户第三方绑定仓储 PostgreSQL 实现"""
import logging
from typing import List, Optional

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.errors import ConflictError
from app.domain.identity.models.third_party import UserIdentity
from app.infrastructure.persistence.identity.models.user_identity import UserIdentityModel

logger = logging.getLogger(__name__)


class DBUserIdentityRepository:
    """基于 PostgreSQL 的用户第三方绑定仓库"""

    def __init__(self, db_session: AsyncSession) -> None:
        self._session = db_session

    async def get_by_id(self, identity_id: str) -> Optional[UserIdentity]:
        """按主键查询绑定

        Args:
            identity_id: 绑定主键
        """
        stmt = select(UserIdentityModel).where(UserIdentityModel.id == identity_id)
        result = await self._session.execute(stmt)
        model = result.scalar_one_or_none()
        return model.to_domain() if model else None

    async def get_by_subject(
            self, provider_code: str, subject_type: str, subject: str,
    ) -> Optional[UserIdentity]:
        """按平台主体唯一键查询绑定

        Args:
            provider_code: 平台标识
            subject_type: 主体类型
            subject: 平台主体
        """
        stmt = select(UserIdentityModel).where(
            UserIdentityModel.provider_code == provider_code,
            UserIdentityModel.subject_type == subject_type,
            UserIdentityModel.subject == subject,
        )
        result = await self._session.execute(stmt)
        model = result.scalar_one_or_none()
        return model.to_domain() if model else None

    async def get_by_user_and_provider(
            self, user_id: str, provider_code: str,
    ) -> Optional[UserIdentity]:
        """查询用户在某平台的绑定

        Args:
            user_id: 用户 ID
            provider_code: 平台标识
        """
        stmt = select(UserIdentityModel).where(
            UserIdentityModel.user_id == user_id,
            UserIdentityModel.provider_code == provider_code,
        )
        result = await self._session.execute(stmt)
        model = result.scalar_one_or_none()
        return model.to_domain() if model else None

    async def list_by_user(self, user_id: str) -> List[UserIdentity]:
        """查询用户的全部绑定，按绑定时间升序

        Args:
            user_id: 用户 ID
        """
        stmt = (
            select(UserIdentityModel)
            .where(UserIdentityModel.user_id == user_id)
            .order_by(UserIdentityModel.bound_at.asc())
        )
        result = await self._session.execute(stmt)
        return [m.to_domain() for m in result.scalars().all()]

    async def save(self, identity: UserIdentity) -> None:
        """新建或更新绑定

        Args:
            identity: 绑定关系

        Raises:
            ConflictError: 违反唯一约束（第三方主体已被绑定或用户在该平台已有绑定）
        """
        stmt = select(UserIdentityModel).where(UserIdentityModel.id == identity.id)
        result = await self._session.execute(stmt)
        existing = result.scalar_one_or_none()

        if existing:
            existing.subject = identity.subject
            existing.subject_type = identity.subject_type
            existing.username = identity.username
            existing.email = identity.email
            existing.avatar = identity.avatar
            existing.raw_profile = identity.raw_profile or {}
            existing.last_login_at = identity.last_login_at
        else:
            self._session.add(UserIdentityModel.from_domain(identity))

        try:
            await self._session.flush()
        except IntegrityError as e:
            logger.warning("user identity unique constraint violated: provider=%s", identity.provider_code)
            raise ConflictError("This third-party account has already been linked to another user") from e

    async def delete(self, identity_id: str) -> None:
        """按主键删除绑定

        Args:
            identity_id: 绑定主键
        """
        stmt = select(UserIdentityModel).where(UserIdentityModel.id == identity_id)
        result = await self._session.execute(stmt)
        model = result.scalar_one_or_none()
        if model:
            await self._session.delete(model)
            await self._session.flush()

    async def count_by_user(self, user_id: str) -> int:
        """统计用户的第三方绑定数量

        Args:
            user_id: 用户 ID
        """
        stmt = select(func.count()).select_from(UserIdentityModel).where(
            UserIdentityModel.user_id == user_id,
        )
        return (await self._session.execute(stmt)).scalar() or 0

    async def count_by_provider(self, provider_code: str) -> int:
        """统计某平台的全部绑定数量

        Args:
            provider_code: 平台标识
        """
        stmt = select(func.count()).select_from(UserIdentityModel).where(
            UserIdentityModel.provider_code == provider_code,
        )
        return (await self._session.execute(stmt)).scalar() or 0
