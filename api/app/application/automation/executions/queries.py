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

"""执行历史子域：任务/用户维度查询与删除。"""
from app.application.errors.exceptions import NotFoundError
from app.domain.automation.models.automation import TaskExecution, TaskType
from typing import List, Optional, Tuple


class ExecutionQueryMixin:
    """执行历史子域：任务/用户维度查询与删除。"""

    # ==================== 执行历史 ====================

    async def list_task_executions(
            self, user_id: str, task_id: str, task_type: TaskType, limit: Optional[int] = None,
            status: Optional[str] = None, trigger_type: Optional[str] = None,
    ) -> List[TaskExecution]:
        """查询指定任务的执行历史(含归属校验, 支持status/trigger_type筛选)

        Args:
            user_id: 用户 ID
            task_id: 任务 ID
            task_type: 任务类型
            limit: 数量上限
            status: 状态
            trigger_type: 触发类型
        """
        if task_type == TaskType.SCHEDULED:
            await self._get_owned_scheduled_task(user_id, task_id)
        else:
            await self._get_owned_template_task(user_id, task_id)
        async with self._uow_factory() as uow:
            return await uow.task_execution.get_by_task(
                task_id, task_type, limit or self._config.history_query_limit,
                status=status, trigger_type=trigger_type,
            )

    async def list_user_executions(
            self, user_id: str, limit: Optional[int] = None,
            status: Optional[str] = None, trigger_type: Optional[str] = None,
            task_id: Optional[str] = None,
    ) -> List[TaskExecution]:
        """查询用户的全局执行历史(按开始时间倒序, 支持status/trigger_type/task_id筛选)

        Args:
            user_id: 用户 ID
            limit: 数量上限
            status: 状态
            trigger_type: 触发类型
            task_id: 任务 ID
        """
        async with self._uow_factory() as uow:
            return await uow.task_execution.get_by_user(
                user_id, limit or self._config.history_query_limit,
                status=status, trigger_type=trigger_type, task_id=task_id,
            )

    async def list_user_executions_paginated(
            self, user_id: str, page: int, page_size: int,
            status: Optional[str] = None, trigger_type: Optional[str] = None,
            task_id: Optional[str] = None, task_name: Optional[str] = None,
    ) -> Tuple[List[TaskExecution], int]:
        """分页查询用户执行历史(支持task_name模糊搜索, 返回(列表, 总数))

        Args:
            user_id: 用户 ID
            page: 页码
            page_size: 每页数量
            status: 状态
            trigger_type: 触发类型
            task_id: 任务 ID
            task_name: 任务名称
        """
        page = max(1, page)
        page_size = max(1, min(page_size, 100))
        offset = (page - 1) * page_size
        async with self._uow_factory() as uow:
            return await uow.task_execution.get_by_user_paginated(
                user_id, offset, page_size,
                status=status, trigger_type=trigger_type,
                task_id=task_id, task_name=task_name,
            )

    async def delete_execution(self, user_id: str, execution_id: str) -> None:
        """删除执行记录(含归属校验, 不存在/非属主→404)

        Args:
            user_id: 用户 ID
            execution_id: 执行 ID
        """
        async with self._uow_factory() as uow:
            execution = await uow.task_execution.get_by_id(execution_id)
            if execution is None or execution.user_id != user_id:
                raise NotFoundError("Execution record not found")
            await uow.task_execution.delete_by_id(execution_id)

    async def get_execution(self, user_id: str, execution_id: str) -> TaskExecution:
        """获取执行详情(含归属校验)

        Args:
            user_id: 用户 ID
            execution_id: 执行 ID
        """
        async with self._uow_factory() as uow:
            execution = await uow.task_execution.get_by_id(execution_id)
        if execution is None or execution.user_id != user_id:
            raise NotFoundError("Execution record not found")
        return execution
