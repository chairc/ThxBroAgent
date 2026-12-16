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

"""基于Postgres的项目仓储实现

风格对齐 infrastructure/repositories/db_automation_repository.py。
"""
import logging
from typing import List, Optional

from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.projects.models.project import Project
from app.domain.projects.repositories.project_repository import ProjectRepository
from app.infrastructure.persistence.projects.models.project import ProjectModel

logger = logging.getLogger(__name__)


class DBProjectRepository(ProjectRepository):
    """项目数据库仓储"""

    def __init__(self, db_session: AsyncSession) -> None:
        self.db_session = db_session

    async def save(self, project: Project) -> None:
        """保存项目

        Args:
            project: 参数
        """
        stmt = select(ProjectModel).where(ProjectModel.id == project.id)
        result = await self.db_session.execute(stmt)
        record = result.scalar_one_or_none()

        if not record:
            record = ProjectModel.from_domain(project)
            self.db_session.add(record)
            return
        record.update_from_domain(project)

    async def get_by_id(self, project_id: str, *, for_update: bool = False) -> Optional[Project]:
        """按 ID 查询项目

        Args:
            project_id: 项目 ID
        """
        stmt = select(ProjectModel).where(ProjectModel.id == project_id)
        if for_update:
            stmt = stmt.with_for_update()
        result = await self.db_session.execute(stmt)
        record = result.scalar_one_or_none()
        return record.to_domain() if record is not None else None

    async def get_by_user(self, user_id: str) -> List[Project]:
        """按用户查询项目

        Args:
            user_id: 用户 ID
        """
        stmt = (
            select(ProjectModel)
            .where(ProjectModel.user_id == user_id)
            .order_by(ProjectModel.created_at.desc())
        )
        result = await self.db_session.execute(stmt)
        return [record.to_domain() for record in result.scalars().all()]

    async def delete_by_id(self, project_id: str) -> None:
        """按 ID 删除项目

        Args:
            project_id: 项目 ID
        """
        stmt = delete(ProjectModel).where(ProjectModel.id == project_id)
        await self.db_session.execute(stmt)
