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

"""模板任务子域：CRUD 与手动触发。"""
from app.domain.automation.models.automation import TaskExecution, TaskType, TemplateTask, TriggerType
from datetime import datetime
from typing import List, Optional
from app.application.automation.base import logger


class TemplateTaskMixin:
    """模板任务子域：CRUD 与手动触发。"""

    # ==================== 模板任务 ====================

    async def create_template_task(
            self,
            user_id: str,
            name: str,
            message: str,
            attachments: List[str],
            description: str = "",
    ) -> TemplateTask:
        """创建模板任务

        Args:
            user_id: 用户 ID
            name: 名称
            message: 消息内容
            attachments: 附件列表
            description: 描述
        """
        task = TemplateTask(
            user_id=user_id,
            name=name,
            message=message,
            attachments=attachments or [],
            description=description,
        )
        async with self._uow_factory() as uow:
            await uow.template_task.save(task)
        logger.info(f"user[{user_id}] created template task[{task.id}]: {name}")
        return task

    async def get_template_task(self, user_id: str, task_id: str) -> TemplateTask:
        """获取模板任务详情(含归属校验)

        Args:
            user_id: 用户 ID
            task_id: 任务 ID
        """
        return await self._get_owned_template_task(user_id, task_id)

    async def list_template_tasks(self, user_id: str) -> List[TemplateTask]:
        """查询用户的所有模板任务

        Args:
            user_id: 用户 ID
        """
        async with self._uow_factory() as uow:
            return await uow.template_task.get_by_user(user_id)

    async def update_template_task(
            self, user_id: str, task_id: str, **updates,
    ) -> TemplateTask:
        """更新模板任务

        Args:
            user_id: 用户 ID
            task_id: 任务 ID
        """
        task = await self._get_owned_template_task(user_id, task_id)
        if "name" in updates:
            task.name = updates["name"]
        if "message" in updates:
            task.message = updates["message"]
        if "attachments" in updates:
            task.attachments = updates["attachments"] or []
        if "description" in updates:
            task.description = updates["description"] or ""
        task.updated_at = datetime.now()
        async with self._uow_factory() as uow:
            await uow.template_task.save(task)
        logger.info(f"user[{user_id}] updated template task[{task_id}]")
        return task

    async def delete_template_task(self, user_id: str, task_id: str) -> None:
        """删除模板任务(级联删历史)

        Args:
            user_id: 用户 ID
            task_id: 任务 ID
        """
        await self._get_owned_template_task(user_id, task_id)
        async with self._uow_factory() as uow:
            await uow.task_execution.delete_by_task(task_id, TaskType.TEMPLATE)
            await uow.template_task.delete_by_id(task_id)
        logger.info(f"user[{user_id}] deleted template task[{task_id}]")

    async def trigger_template_task(
            self,
            user_id: str,
            task_id: str,
            message_override: Optional[str] = None,
            attachments_override: Optional[List[str]] = None,
    ) -> TaskExecution:
        """触发模板任务执行(支持message/attachments覆盖)

        Args:
            user_id: 用户 ID
            task_id: 任务 ID
            message_override: 消息覆盖值
            attachments_override: 附件覆盖值
        """
        await self._get_owned_template_task(user_id, task_id)
        return await self._executor.trigger(
            task_type=TaskType.TEMPLATE,
            task_id=task_id,
            trigger_type=TriggerType.MANUAL,
            message_override=message_override,
            attachments_override=attachments_override,
        )
