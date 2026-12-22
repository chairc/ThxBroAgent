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

"""PostgreSQL implementation for verified user contacts."""
from typing import List, Optional

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError

from app.domain.errors import ConflictError
from app.domain.identity.models.user_contact import UserContact
from app.infrastructure.persistence.identity.models.user_contact import UserContactModel


class DBUserContactRepository:
    """Persist verified contact ownership in PostgreSQL."""

    def __init__(self, db_session: AsyncSession) -> None:
        self._session = db_session

    async def save(self, contact: UserContact) -> None:
        """保存已验证的联系方式归属

        Args:
            contact: 联系方式领域对象

        Raises:
            ConflictError: 联系方式已被其他用户占用
        """
        self._session.add(UserContactModel.from_domain(contact))
        try:
            await self._session.flush()
        except IntegrityError:
            raise ConflictError("Unable to claim the supplied contact") from None
        await self._session.flush()

    async def get_by_value(self, channel: str, normalized_value: str) -> Optional[UserContact]:
        """按渠道与归一化值查询联系方式归属

        Args:
            channel: 联系方式渠道
            normalized_value: 归一化后的联系方式值

        Returns:
            命中的联系方式领域对象；未命中返回 None
        """
        stmt = select(UserContactModel).where(
            UserContactModel.channel == channel,
            UserContactModel.normalized_value == normalized_value,
        )
        result = await self._session.execute(stmt)
        model = result.scalar_one_or_none()
        return model.to_domain() if model else None

    async def list_for_user(self, user_id: str) -> List[UserContact]:
        """列出用户全部已验证的联系方式

        Args:
            user_id: 用户 ID

        Returns:
            联系方式领域对象列表
        """
        stmt = select(UserContactModel).where(UserContactModel.user_id == user_id)
        result = await self._session.execute(stmt)
        return [model.to_domain() for model in result.scalars().all()]

    async def delete_by_user_and_channel(self, user_id: str, channel: str) -> None:
        """删除用户指定渠道的联系方式归属

        Args:
            user_id: 用户 ID
            channel: 联系方式渠道
        """
        await self._session.execute(
            delete(UserContactModel).where(
                UserContactModel.user_id == user_id,
                UserContactModel.channel == channel,
            ),
        )
        await self._session.flush()

    async def delete_for_user(self, user_id: str) -> None:
        """删除用户全部联系方式归属

        Args:
            user_id: 用户 ID
        """
        await self._session.execute(
            delete(UserContactModel).where(UserContactModel.user_id == user_id),
        )
        await self._session.flush()
