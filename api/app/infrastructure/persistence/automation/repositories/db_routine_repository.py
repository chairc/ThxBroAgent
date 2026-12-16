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

"""基于Postgres的自动化例程仓储实现。"""
from typing import List, Optional

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.automation.models.routine import Routine
from app.infrastructure.persistence.automation.models.automation import RoutineModel, ScheduledTaskModel


class DBRoutineRepository:
    """Q5例程数据库仓储"""

    def __init__(self, db_session: AsyncSession) -> None:
        self.db_session = db_session

    async def save(self, routine: Routine) -> None:
        """保存自动化任务

        Args:
            routine: 参数
        """
        stmt = select(RoutineModel).where(RoutineModel.id == routine.id)
        result = await self.db_session.execute(stmt)
        record = result.scalar_one_or_none()
        if not record:
            self.db_session.add(RoutineModel.from_domain(routine))
            return
        record.update_from_domain(routine)

    async def get_by_id(self, routine_id: str) -> Optional[Routine]:
        """按 ID 查询自动化任务

        Args:
            routine_id: 参数
        """
        stmt = select(RoutineModel).where(RoutineModel.id == routine_id)
        result = await self.db_session.execute(stmt)
        record = result.scalar_one_or_none()
        return record.to_domain() if record is not None else None

    async def get_by_user(self, user_id: str) -> List[Routine]:
        """按用户查询自动化任务

        Args:
            user_id: 用户 ID
        """
        stmt = (
            select(RoutineModel)
            .where(RoutineModel.user_id == user_id)
            .order_by(RoutineModel.created_at.desc())
        )
        result = await self.db_session.execute(stmt)
        return [record.to_domain() for record in result.scalars().all()]

    async def count_task_bindings(self, routine_id: str) -> int:
        """统计任务绑定数

        Args:
            routine_id: 参数
        """
        stmt = (
            select(func.count())
            .select_from(ScheduledTaskModel)
            .where(ScheduledTaskModel.routine_id == routine_id)
        )
        result = await self.db_session.execute(stmt)
        return int(result.scalar() or 0)

    async def delete_by_id(self, routine_id: str) -> None:
        """按 ID 删除自动化任务

        Args:
            routine_id: 参数
        """
        stmt = delete(RoutineModel).where(RoutineModel.id == routine_id)
        await self.db_session.execute(stmt)
