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

"""自动化子域共享基类：依赖注入与归属校验。"""
import logging

from app.application.errors.exceptions import NotFoundError
from app.domain.automation.models.automation import ScheduledTask, TemplateTask
from app.domain.automation.repositories.automation_repository import ScheduledTaskRepository

logger = logging.getLogger("app.application.automation.automation_service")


class AutomationBaseMixin:
    """自动化子域共享基类：依赖注入与归属校验。"""

    # ==================== 内部校验方法 ====================

    async def _get_owned_scheduled_task(
            self, user_id: str, task_id: str, *, locked_repo: ScheduledTaskRepository | None = None,
    ) -> ScheduledTask:
        """写入时在调用者事务内锁定任务并检查归属，读取时沿用短事务"""
        if locked_repo is not None:
            task = await locked_repo.get_by_id(task_id, for_update=True)
        else:
            async with self._uow_factory() as uow:
                task = await uow.scheduled_task.get_by_id(task_id)
        if task is None or task.user_id != user_id:
            raise NotFoundError("Scheduled task not found")
        return task

    async def _get_owned_template_task(self, user_id: str, task_id: str) -> TemplateTask:
        """加载模板任务并校验归属(不存在/非属主→404, 不泄露存在性)"""
        async with self._uow_factory() as uow:
            task = await uow.template_task.get_by_id(task_id)
        if task is None or task.user_id != user_id:
            raise NotFoundError("Template task not found")
        return task

    async def _get_owned_routine(self, user_id: str, routine_id: str):
        """加载属主例程(经RoutineService统一归属校验,非属主/不存在404)"""
        service = await self._routine_service_provider()
        return await service.get_routine(user_id, routine_id)
