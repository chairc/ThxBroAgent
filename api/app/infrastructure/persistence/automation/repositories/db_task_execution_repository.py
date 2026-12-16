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

"""基于Postgres的任务执行记录仓储实现。"""
from datetime import datetime
from typing import List, Optional, Tuple

from sqlalchemy import and_, delete, func, or_, select, text, update
from sqlalchemy.sql.elements import ColumnElement
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.automation.models.automation import TaskExecution, TaskType, TriggerType
from app.domain.automation.repositories.automation_repository import TaskExecutionRepository
from app.infrastructure.persistence.automation.models.automation import TaskExecutionModel


def _trigger_filter(trigger_type: str) -> ColumnElement[bool]:
    """与历史列表按手动和非手动分组的口径保持一致"""
    if trigger_type == "automatic":
        return TaskExecutionModel.trigger_type != TriggerType.MANUAL.value
    return TaskExecutionModel.trigger_type == trigger_type


class DBTaskExecutionRepository(TaskExecutionRepository):
    """任务执行记录数据库仓储"""

    def __init__(self, db_session: AsyncSession) -> None:
        self.db_session = db_session

    async def save(self, execution: TaskExecution) -> None:
        """保存自动化任务

        Args:
            execution: 参数
        """
        stmt = select(TaskExecutionModel).where(TaskExecutionModel.id == execution.id)
        result = await self.db_session.execute(stmt)
        record = result.scalar_one_or_none()

        if not record:
            record = TaskExecutionModel.from_domain(execution)
            self.db_session.add(record)
            return
        record.update_from_domain(execution)

    async def set_session_id(self, execution_id: str, session_id: str) -> None:
        """设置会话绑定

        Args:
            execution_id: 参数
            session_id: 会话 ID
        """
        await self.db_session.execute(
            update(TaskExecutionModel)
            .where(TaskExecutionModel.id == execution_id)
            .values(session_id=session_id)
        )

    async def get_by_id(self, execution_id: str) -> Optional[TaskExecution]:
        """按 ID 查询自动化任务

        Args:
            execution_id: 参数
        """
        stmt = select(TaskExecutionModel).where(TaskExecutionModel.id == execution_id)
        result = await self.db_session.execute(stmt)
        record = result.scalar_one_or_none()
        return record.to_domain() if record is not None else None

    async def get_by_task(
        self, task_id: str, task_type: TaskType, limit: int = 50,
        status: Optional[str] = None, trigger_type: Optional[str] = None,
    ) -> List[TaskExecution]:
        """按任务查询绑定

        Args:
            task_id: 任务 ID
            task_type: 参数
            limit: 返回数量上限
            status: 状态
            trigger_type: 参数
        """
        conditions = [
            TaskExecutionModel.task_id == task_id,
            TaskExecutionModel.task_type == task_type.value,
        ]
        if status:
            conditions.append(TaskExecutionModel.status == status)
        if trigger_type:
            conditions.append(_trigger_filter(trigger_type))
        stmt = (
            select(TaskExecutionModel)
            .where(*conditions)
            .order_by(TaskExecutionModel.started_at.desc().nullslast())
            .limit(limit)
        )
        result = await self.db_session.execute(stmt)
        return [record.to_domain() for record in result.scalars().all()]

    async def get_by_user(
        self, user_id: str, limit: int = 50,
        status: Optional[str] = None, trigger_type: Optional[str] = None,
        task_id: Optional[str] = None,
    ) -> List[TaskExecution]:
        """按用户查询自动化任务

        Args:
            user_id: 用户 ID
            limit: 返回数量上限
            status: 状态
            trigger_type: 参数
            task_id: 任务 ID
        """
        conditions = [TaskExecutionModel.user_id == user_id]
        if status:
            conditions.append(TaskExecutionModel.status == status)
        if trigger_type:
            conditions.append(_trigger_filter(trigger_type))
        if task_id:
            conditions.append(TaskExecutionModel.task_id == task_id)
        stmt = (
            select(TaskExecutionModel)
            .where(*conditions)
            .order_by(TaskExecutionModel.started_at.desc().nullslast())
            .limit(limit)
        )
        result = await self.db_session.execute(stmt)
        return [record.to_domain() for record in result.scalars().all()]

    async def get_by_user_paginated(
        self, user_id: str, offset: int, limit: int,
        status: Optional[str] = None, trigger_type: Optional[str] = None,
        task_id: Optional[str] = None, task_name: Optional[str] = None,
    ) -> Tuple[List[TaskExecution], int]:
        """按用户分页查询自动化任务

        Args:
            user_id: 用户 ID
            offset: 偏移量
            limit: 返回数量上限
            status: 状态
            trigger_type: 参数
            task_id: 任务 ID
            task_name: 参数
        """
        conditions = [TaskExecutionModel.user_id == user_id]
        if status:
            conditions.append(TaskExecutionModel.status == status)
        if trigger_type:
            conditions.append(_trigger_filter(trigger_type))
        if task_id:
            conditions.append(TaskExecutionModel.task_id == task_id)
        if task_name:
            conditions.append(TaskExecutionModel.task_name.ilike(f"%{task_name}%"))

        # 总数查询
        count_stmt = select(func.count()).select_from(TaskExecutionModel).where(*conditions)
        total = (await self.db_session.execute(count_stmt)).scalar() or 0

        # 分页查询
        stmt = (
            select(TaskExecutionModel)
            .where(*conditions)
            .order_by(TaskExecutionModel.started_at.desc().nullslast())
            .offset(offset)
            .limit(limit)
        )
        result = await self.db_session.execute(stmt)
        executions = [record.to_domain() for record in result.scalars().all()]
        return executions, total

    async def delete_by_id(self, execution_id: str) -> None:
        """按 ID 删除自动化任务

        Args:
            execution_id: 参数
        """
        await self.db_session.execute(
            delete(TaskExecutionModel).where(TaskExecutionModel.id == execution_id)
        )

    async def get_running_by_task(
        self, task_id: str, task_type: TaskType,
    ) -> Optional[TaskExecution]:
        """查询任务下运行中的记录

        Args:
            task_id: 任务 ID
            task_type: 参数
        """
        stmt = (
            select(TaskExecutionModel)
            .where(
                TaskExecutionModel.task_id == task_id,
                TaskExecutionModel.task_type == task_type.value,
                TaskExecutionModel.status == "running",
            )
            .limit(1)
        )
        result = await self.db_session.execute(stmt)
        record = result.scalar_one_or_none()
        return record.to_domain() if record is not None else None

    async def claim_running(
        self,
        execution: TaskExecution,
        now: datetime,
        stale_before: datetime,
    ) -> bool:
        """认领可运行的任务

        Args:
            execution: 参数
            now: 当前时间
            stale_before: 参数
        """
        lock_key = f"{execution.task_type.value}:{execution.task_id}"
        await self.db_session.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:key))"),
            {"key": lock_key},
        )
        # 1.先回收该任务租约已过期的旧running记录(崩溃副本遗留)
        await self.db_session.execute(
            update(TaskExecutionModel)
            .where(
                TaskExecutionModel.task_id == execution.task_id,
                TaskExecutionModel.task_type == execution.task_type.value,
                TaskExecutionModel.status == "running",
                or_(
                    TaskExecutionModel.lease_expires_at < now,
                    and_(
                        TaskExecutionModel.lease_expires_at.is_(None),
                        TaskExecutionModel.started_at < stale_before,
                    ),
                ),
            )
            .values(
                status="failed",
                finished_at=now,
                error="执行租约已过期, 判定为孤儿任务",
                lease_expires_at=None,
            )
        )
        # 2.仍有活跃running则拒绝本次认领
        active_stmt = (
            select(TaskExecutionModel.id)
            .where(
                TaskExecutionModel.task_id == execution.task_id,
                TaskExecutionModel.task_type == execution.task_type.value,
                TaskExecutionModel.status == "running",
            )
            .limit(1)
        )
        active = (await self.db_session.execute(active_stmt)).scalar_one_or_none()
        if active is not None:
            return False
        # 3.插入本次running记录(与上面的检查处于同一事务+advisory lock内)
        self.db_session.add(TaskExecutionModel.from_domain(execution))
        return True

    async def renew_lease(
        self,
        execution_id: str,
        worker_id: str,
        lease_expires_at: datetime,
    ) -> bool:
        """续期租约

        Args:
            execution_id: 参数
            worker_id: 参数
            lease_expires_at: 参数
        """
        stmt = (
            update(TaskExecutionModel)
            .where(
                TaskExecutionModel.id == execution_id,
                TaskExecutionModel.worker_id == worker_id,
                TaskExecutionModel.status == "running",
            )
            .values(lease_expires_at=lease_expires_at)
        )
        result = await self.db_session.execute(stmt)
        return (result.rowcount or 0) > 0

    async def finalize_running(
        self,
        execution_id: str,
        worker_id: str,
        status: str,
        error: Optional[str],
        finished_at: datetime,
    ) -> bool:
        """收口运行中的任务

        Args:
            execution_id: 参数
            worker_id: 参数
            status: 状态
            error: 参数
            finished_at: 参数
        """
        stmt = (
            update(TaskExecutionModel)
            .where(
                TaskExecutionModel.id == execution_id,
                TaskExecutionModel.worker_id == worker_id,
                TaskExecutionModel.status == "running",
            )
            .values(
                status=status,
                error=error,
                finished_at=finished_at,
                lease_expires_at=None,
            )
        )
        result = await self.db_session.execute(stmt)
        return (result.rowcount or 0) > 0

    async def fail_expired_running(
        self,
        now: datetime,
        stale_before: datetime,
        error: str,
    ) -> int:
        """把超时的运行中任务置为失败

        Args:
            now: 当前时间
            stale_before: 参数
            error: 参数
        """
        stmt = (
            update(TaskExecutionModel)
            .where(
                TaskExecutionModel.status == "running",
                or_(
                    TaskExecutionModel.lease_expires_at < now,
                    and_(
                        TaskExecutionModel.lease_expires_at.is_(None),
                        TaskExecutionModel.started_at < stale_before,
                    ),
                ),
            )
            .values(
                status="failed",
                finished_at=now,
                error=error,
                lease_expires_at=None,
            )
        )
        result = await self.db_session.execute(stmt)
        return result.rowcount or 0

    async def get_all_running(self) -> List[TaskExecution]:
        """查询所有执行中的记录(诊断/兼容用)"""
        stmt = (
            select(TaskExecutionModel)
            .where(TaskExecutionModel.status == "running")
            .order_by(TaskExecutionModel.started_at.asc())
        )
        result = await self.db_session.execute(stmt)
        return [record.to_domain() for record in result.scalars().all()]

    async def delete_by_task(self, task_id: str, task_type: TaskType) -> None:
        """按任务删除绑定

        Args:
            task_id: 任务 ID
            task_type: 参数
        """
        stmt = delete(TaskExecutionModel).where(
            TaskExecutionModel.task_id == task_id,
            TaskExecutionModel.task_type == task_type.value,
        )
        await self.db_session.execute(stmt)
