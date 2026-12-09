#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""自动化子域共享基类：依赖注入与归属校验。"""
import logging

from app.application.errors.exceptions import NotFoundError
from app.domain.automation.models.automation import ScheduledTask, TemplateTask

logger = logging.getLogger("app.application.automation.automation_service")


class AutomationBaseMixin:
    """自动化子域共享基类：依赖注入与归属校验。"""

    # ==================== 内部校验方法 ====================

    async def _get_owned_scheduled_task(self, user_id: str, task_id: str) -> ScheduledTask:
        """加载定时任务并校验归属(不存在/非属主→404, 不泄露存在性)"""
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
