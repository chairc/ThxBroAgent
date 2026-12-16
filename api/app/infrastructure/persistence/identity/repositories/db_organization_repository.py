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

"""基于 Postgres 的组织仓储实现。"""
import logging
from typing import List, Optional, Tuple

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.identity.models.organization import Organization, OrganizationMember
from app.domain.identity.repositories.organization_repository import OrganizationRepository
from app.infrastructure.persistence.identity.models.organization import (
    OrganizationMemberModel,
    OrganizationModel,
)

logger = logging.getLogger(__name__)


class DBOrganizationRepository(OrganizationRepository):
    """组织数据库仓储"""

    def __init__(self, db_session: AsyncSession) -> None:
        self.db_session = db_session

    async def save(self, organization: Organization) -> None:
        """保存组织（不存在则新建）

        Args:
            organization: 组织对象
        """
        record = await self.db_session.get(OrganizationModel, organization.id)
        if record is None:
            self.db_session.add(OrganizationModel(
                id=organization.id,
                slug=organization.slug,
                name=organization.name,
                description=organization.description,
                owner_user_id=organization.owner_user_id,
                status=organization.status.value,
            ))
            # 显式落库: 成员与角色授予会引用该组织, 依赖父行先存在
            await self.db_session.flush()
            return
        record.slug = organization.slug
        record.name = organization.name
        record.description = organization.description
        record.owner_user_id = organization.owner_user_id
        record.status = organization.status.value

    async def get_by_id(self, org_id: str) -> Optional[Organization]:
        """按 ID 查询组织

        Args:
            org_id: 组织 ID
        """
        record = await self.db_session.get(OrganizationModel, org_id)
        return record.to_domain() if record is not None else None

    async def get_by_slug(self, slug: str) -> Optional[Organization]:
        """按 slug 查询组织

        Args:
            slug: 组织唯一标识
        """
        stmt = select(OrganizationModel).where(OrganizationModel.slug == slug)
        record = (await self.db_session.execute(stmt)).scalar_one_or_none()
        return record.to_domain() if record is not None else None

    async def list_paginated(
        self, offset: int, limit: int,
        search: Optional[str] = None, status: Optional[str] = None,
    ) -> Tuple[List[Organization], int]:
        """分页查询组织

        Args:
            offset: 偏移量
            limit: 返回数量上限
            search: 名称或 slug 关键词
            status: 组织状态筛选
        """
        conditions = []
        if status:
            conditions.append(OrganizationModel.status == status)
        if search:
            keyword = f"%{search.strip()}%"
            conditions.append(
                OrganizationModel.name.ilike(keyword) | OrganizationModel.slug.ilike(keyword)
            )

        base = select(OrganizationModel)
        count_stmt = select(func.count()).select_from(OrganizationModel)
        if conditions:
            base = base.where(*conditions)
            count_stmt = count_stmt.where(*conditions)

        total = int((await self.db_session.execute(count_stmt)).scalar_one())
        stmt = (
            base.order_by(OrganizationModel.created_at.desc())
            .offset(offset).limit(limit)
        )
        records = (await self.db_session.execute(stmt)).scalars().all()
        return [record.to_domain() for record in records], total

    async def delete(self, org_id: str) -> bool:
        """删除组织（成员/组织角色/授权由数据库级联清理）

        Args:
            org_id: 组织 ID

        Returns:
            是否删除了组织；组织不存在时返回 False
        """
        result = await self.db_session.execute(
            delete(OrganizationModel).where(OrganizationModel.id == org_id),
        )
        return bool(result.rowcount)

    async def list_by_user(self, user_id: str) -> List[Organization]:
        """查询用户所属组织

        Args:
            user_id: 用户 ID
        """
        stmt = (
            select(OrganizationModel)
            .join(OrganizationMemberModel, OrganizationMemberModel.org_id == OrganizationModel.id)
            .where(OrganizationMemberModel.user_id == user_id)
            .order_by(OrganizationModel.name.asc())
        )
        records = (await self.db_session.execute(stmt)).scalars().all()
        return [record.to_domain() for record in records]

    async def list_members(self, org_id: str) -> List[OrganizationMember]:
        """查询组织成员

        Args:
            org_id: 组织 ID
        """
        stmt = (
            select(OrganizationMemberModel)
            .where(OrganizationMemberModel.org_id == org_id)
            .order_by(OrganizationMemberModel.joined_at.asc())
        )
        records = (await self.db_session.execute(stmt)).scalars().all()
        return [record.to_domain() for record in records]

    async def get_member(self, org_id: str, user_id: str) -> Optional[OrganizationMember]:
        """查询单个成员关系

        Args:
            org_id: 组织 ID
            user_id: 用户 ID
        """
        stmt = select(OrganizationMemberModel).where(
            OrganizationMemberModel.org_id == org_id,
            OrganizationMemberModel.user_id == user_id,
        )
        record = (await self.db_session.execute(stmt)).scalar_one_or_none()
        return record.to_domain() if record is not None else None

    async def add_member(self, member: OrganizationMember) -> None:
        """新增成员关系

        Args:
            member: 成员对象
        """
        self.db_session.add(OrganizationMemberModel(
            id=member.id,
            org_id=member.org_id,
            user_id=member.user_id,
            status=member.status.value,
            invited_by=member.invited_by,
        ))

    async def remove_member(self, org_id: str, user_id: str) -> None:
        """移除成员关系

        Args:
            org_id: 组织 ID
            user_id: 用户 ID
        """
        await self.db_session.execute(
            delete(OrganizationMemberModel).where(
                OrganizationMemberModel.org_id == org_id,
                OrganizationMemberModel.user_id == user_id,
            )
        )

    async def count_members(self, org_id: str) -> int:
        """统计组织成员数

        Args:
            org_id: 组织 ID
        """
        stmt = select(func.count()).select_from(OrganizationMemberModel).where(
            OrganizationMemberModel.org_id == org_id,
        )
        return int((await self.db_session.execute(stmt)).scalar_one())

    async def count_members_by_org_ids(self, org_ids: List[str]) -> dict[str, int]:
        """批量统计组织成员数

        Args:
            org_ids: 组织 ID 列表
        """
        if not org_ids:
            return {}
        stmt = (
            select(OrganizationMemberModel.org_id, func.count())
            .where(OrganizationMemberModel.org_id.in_(org_ids))
            .group_by(OrganizationMemberModel.org_id)
        )
        rows = (await self.db_session.execute(stmt)).all()
        return {org_id: int(count) for org_id, count in rows}

    async def count_members_by_user_ids(self, user_ids: List[str]) -> dict[str, int]:
        """批量统计用户所属组织数

        Args:
            user_ids: 用户 ID 列表
        """
        if not user_ids:
            return {}
        stmt = (
            select(OrganizationMemberModel.user_id, func.count())
            .where(OrganizationMemberModel.user_id.in_(user_ids))
            .group_by(OrganizationMemberModel.user_id)
        )
        rows = (await self.db_session.execute(stmt)).all()
        return {user_id: int(count) for user_id, count in rows}

    async def count_by_status(self, status: str) -> int:
        """按状态统计组织数

        Args:
            status: 组织状态
        """
        stmt = select(func.count()).select_from(OrganizationModel).where(
            OrganizationModel.status == status,
        )
        return int((await self.db_session.execute(stmt)).scalar_one())
