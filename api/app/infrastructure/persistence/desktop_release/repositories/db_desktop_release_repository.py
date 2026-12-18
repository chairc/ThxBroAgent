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

"""桌面端发布记录Postgres仓储实现(AV轮版本管理)"""
import logging
from typing import List, Optional

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.desktop_release.models.desktop_release import DesktopRelease
from app.domain.desktop_release.repositories.desktop_release_repository import IDesktopReleaseRepository
from app.infrastructure.persistence.desktop_release.models.desktop_release import DesktopReleaseModel

logger = logging.getLogger(__name__)


class DBDesktopReleaseRepository(IDesktopReleaseRepository):
    """基于Postgres的桌面端发布记录仓储"""

    def __init__(self, db_session: AsyncSession):
        self.db_session = db_session

    @staticmethod
    def _to_domain(model: DesktopReleaseModel) -> DesktopRelease:
        """ORM模型→领域模型"""
        return DesktopRelease(
            id=model.id,
            version=model.version,
            notes=model.notes or "",
            file_id=model.file_id or "",
            file_url=model.file_url or "",
            filename=model.filename or "",
            file_size=int(model.file_size or 0),
            created_at=model.created_at,
        )

    async def save(self, release: DesktopRelease) -> None:
        """保存桌面端发布记录

        Args:
            release: 参数
        """
        self.db_session.add(DesktopReleaseModel(
            id=release.id,
            version=release.version,
            notes=release.notes or "",
            file_id=release.file_id,
            file_url=release.file_url,
            filename=release.filename[:255],
            file_size=release.file_size,
            created_at=release.created_at,
        ))

    async def get_latest(self) -> Optional[DesktopRelease]:
        """读取最新记录
        """
        stmt = (
            select(DesktopReleaseModel)
            .order_by(DesktopReleaseModel.created_at.desc())
            .limit(1)
        )
        result = await self.db_session.execute(stmt)
        model = result.scalar_one_or_none()
        return self._to_domain(model) if model else None

    async def get_by_version(self, version: str) -> Optional[DesktopRelease]:
        """按版本查询记录

        Args:
            version: 参数
        """
        stmt = select(DesktopReleaseModel).where(DesktopReleaseModel.version == version)
        result = await self.db_session.execute(stmt)
        model = result.scalar_one_or_none()
        return self._to_domain(model) if model else None

    async def list_all(self, limit: int = 50, offset: int = 0) -> List[DesktopRelease]:
        """查询桌面端发布记录

        Args:
            limit: 返回数量上限
            offset: 偏移量
        """
        stmt = (
            select(DesktopReleaseModel)
            .order_by(DesktopReleaseModel.created_at.desc())
            .offset(max(0, offset))
            .limit(limit)
        )
        result = await self.db_session.execute(stmt)
        return [self._to_domain(m) for m in result.scalars().all()]

    async def count_all(self) -> int:
        """统计桌面端发布记录总数
        """
        from sqlalchemy import func
        stmt = select(func.count()).select_from(DesktopReleaseModel)
        result = await self.db_session.execute(stmt)
        return int(result.scalar_one() or 0)

    async def get_by_id(self, release_id: str) -> Optional[DesktopRelease]:
        """按 ID 查询桌面端发布记录

        Args:
            release_id: 参数
        """
        model = await self.db_session.get(DesktopReleaseModel, release_id)
        return self._to_domain(model) if model else None

    async def delete(self, release_id: str) -> int:
        """删除桌面端发布记录

        Args:
            release_id: 参数
        """
        result = await self.db_session.execute(
            delete(DesktopReleaseModel).where(DesktopReleaseModel.id == release_id)
        )
        return int(result.rowcount or 0)
