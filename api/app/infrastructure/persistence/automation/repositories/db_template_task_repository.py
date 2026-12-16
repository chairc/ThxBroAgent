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

"""基于Postgres的模板任务仓储实现。"""
from datetime import datetime
from typing import List, Optional

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.automation.models.automation import TemplateTask
from app.domain.automation.repositories.automation_repository import TemplateTaskRepository
from app.infrastructure.persistence.automation.models.automation import TemplateTaskModel


class DBTemplateTaskRepository(TemplateTaskRepository):
    """模板任务数据库仓储"""

    def __init__(self, db_session: AsyncSession) -> None:
        self.db_session = db_session

    async def save(self, task: TemplateTask) -> None:
        """保存自动化任务

        Args:
            task: 参数
        """
        stmt = select(TemplateTaskModel).where(TemplateTaskModel.id == task.id)
        result = await self.db_session.execute(stmt)
        record = result.scalar_one_or_none()

        if not record:
            record = TemplateTaskModel.from_domain(task)
            self.db_session.add(record)
            return
        record.update_from_domain(task)

    async def get_by_id(self, task_id: str) -> Optional[TemplateTask]:
        """按 ID 查询自动化任务

        Args:
            task_id: 任务 ID
        """
        stmt = select(TemplateTaskModel).where(TemplateTaskModel.id == task_id)
        result = await self.db_session.execute(stmt)
        record = result.scalar_one_or_none()
        return record.to_domain() if record is not None else None

    async def get_by_user(self, user_id: str) -> List[TemplateTask]:
        """按用户查询自动化任务

        Args:
            user_id: 用户 ID
        """
        stmt = (
            select(TemplateTaskModel)
            .where(TemplateTaskModel.user_id == user_id)
            .order_by(TemplateTaskModel.created_at.desc())
        )
        result = await self.db_session.execute(stmt)
        return [record.to_domain() for record in result.scalars().all()]

    async def delete_by_id(self, task_id: str) -> None:
        """按 ID 删除自动化任务

        Args:
            task_id: 任务 ID
        """
        stmt = delete(TemplateTaskModel).where(TemplateTaskModel.id == task_id)
        await self.db_session.execute(stmt)

    async def update_last_triggered_at(self, task_id: str, triggered_at: datetime) -> None:
        """更新最近触发时间

        Args:
            task_id: 任务 ID
            triggered_at: 参数
        """
        stmt = (
            update(TemplateTaskModel)
            .where(TemplateTaskModel.id == task_id)
            .values(last_triggered_at=triggered_at)
        )
        await self.db_session.execute(stmt)
