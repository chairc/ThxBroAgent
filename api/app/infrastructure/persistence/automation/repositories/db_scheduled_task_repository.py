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

"""基于Postgres的定时任务仓储实现。"""
from datetime import datetime
from typing import List, Optional

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.automation.models.automation import ScheduleType, ScheduledTask
from app.domain.automation.repositories.automation_repository import ScheduledTaskRepository
from app.infrastructure.persistence.automation.models.automation import ScheduledTaskModel


class DBScheduledTaskRepository(ScheduledTaskRepository):
    """定时任务数据库仓储"""

    def __init__(self, db_session: AsyncSession) -> None:
        self.db_session = db_session

    async def save(self, task: ScheduledTask) -> None:
        """保存自动化任务

        Args:
            task: 参数
        """
        stmt = select(ScheduledTaskModel).where(ScheduledTaskModel.id == task.id)
        result = await self.db_session.execute(stmt)
        record = result.scalar_one_or_none()

        if not record:
            record = ScheduledTaskModel.from_domain(task)
            self.db_session.add(record)
            return
        record.update_from_domain(task)

    async def get_by_id(self, task_id: str, *, for_update: bool = False) -> Optional[ScheduledTask]:
        """读取排程，修改或消费时锁定同一行直到事务结束"""
        stmt = select(ScheduledTaskModel).where(ScheduledTaskModel.id == task_id)
        if for_update:
            stmt = stmt.with_for_update()
        result = await self.db_session.execute(stmt)
        record = result.scalar_one_or_none()
        return record.to_domain() if record is not None else None

    async def get_by_user(self, user_id: str) -> List[ScheduledTask]:
        """按用户查询自动化任务

        Args:
            user_id: 用户 ID
        """
        stmt = (
            select(ScheduledTaskModel)
            .where(ScheduledTaskModel.user_id == user_id)
            .order_by(ScheduledTaskModel.created_at.desc())
        )
        result = await self.db_session.execute(stmt)
        return [record.to_domain() for record in result.scalars().all()]

    async def get_all_enabled(self) -> List[ScheduledTask]:
        """查询所有启用的定时任务(调度器reconcile用)"""
        stmt = (
            select(ScheduledTaskModel)
            .where(ScheduledTaskModel.enabled.is_(True))
            .order_by(ScheduledTaskModel.created_at.asc())
        )
        result = await self.db_session.execute(stmt)
        return [record.to_domain() for record in result.scalars().all()]

    async def delete_by_id(self, task_id: str) -> None:
        """按 ID 删除自动化任务

        Args:
            task_id: 任务 ID
        """
        stmt = delete(ScheduledTaskModel).where(ScheduledTaskModel.id == task_id)
        await self.db_session.execute(stmt)

    async def update_last_run_at(self, task_id: str, run_at: datetime) -> None:
        """更新最近执行时间

        Args:
            task_id: 任务 ID
            run_at: 参数
        """
        stmt = (
            update(ScheduledTaskModel)
            .where(ScheduledTaskModel.id == task_id)
            .values(last_run_at=run_at)
        )
        await self.db_session.execute(stmt)

    async def update_next_run_at(self, task_id: str, next_run_at: Optional[datetime]) -> None:
        """更新下次执行时间

        Args:
            task_id: 任务 ID
            next_run_at: 参数
        """
        stmt = (
            update(ScheduledTaskModel)
            .where(ScheduledTaskModel.id == task_id)
            .values(next_run_at=next_run_at)
        )
        await self.db_session.execute(stmt)

    async def list_mcp_event_server_names(self) -> List[str]:
        """查询启用mcp_event任务订阅的MCP服务名(去重)"""
        stmt = (
            select(ScheduledTaskModel.mcp_server_name)
            .where(
                ScheduledTaskModel.enabled.is_(True),
                ScheduledTaskModel.schedule_type == ScheduleType.MCP_EVENT.value,
                ScheduledTaskModel.mcp_server_name.isnot(None),
            )
            .distinct()
        )
        result = await self.db_session.execute(stmt)
        return [name for name in result.scalars().all() if name]

    async def get_enabled_by_mcp_server(self, server_name: str) -> List[ScheduledTask]:
        """查询 MCP 服务下启用的记录

        Args:
            server_name: 参数
        """
        stmt = (
            select(ScheduledTaskModel)
            .where(
                ScheduledTaskModel.enabled.is_(True),
                ScheduledTaskModel.schedule_type == ScheduleType.MCP_EVENT.value,
                ScheduledTaskModel.mcp_server_name == server_name,
            )
            .order_by(ScheduledTaskModel.created_at.asc())
        )
        result = await self.db_session.execute(stmt)
        return [record.to_domain() for record in result.scalars().all()]
