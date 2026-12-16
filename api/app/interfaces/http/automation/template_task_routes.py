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

"""模板任务路由 - CRUD/触发执行(支持override)/执行历史

路由前缀: /template-tasks, tags=["模板任务模块"]
鉴权: 全部端点 Depends(get_current_user_id), 仓储层带user_id过滤(§2.8)
"""
import logging

from fastapi import APIRouter, Depends, Query

from app.application.automation.service import AutomationService
from app.core.security import get_current_user_id
from app.domain.automation.models.automation import TaskType
from app.interfaces.schemas import Response, as_utc
from app.interfaces.schemas.automation.automation import (
    TemplateTaskCreateRequest,
    TemplateTaskUpdateRequest,
    TemplateTaskTriggerRequest,
    TemplateTaskItem,
    ListTemplateTaskResponse,
    CreateTaskResponse,
    TriggerTaskResponse,
    ListTaskExecutionResponse,
    TaskExecutionItem,
)
from app.bootstrap.wiring.automation import get_automation_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/template-tasks", tags=["模板任务模块"])


def _to_task_item(task) -> TemplateTaskItem:
    """模板任务领域模型→列表条目Schema

    时间字段统一经 as_utc 补UTC标识(详见 as_utc 文档)。
    """
    return TemplateTaskItem(
        task_id=task.id,
        name=task.name,
        description=task.description,
        message=task.message,
        attachments=task.attachments,
        last_triggered_at=as_utc(task.last_triggered_at),
        created_at=as_utc(task.created_at),
        updated_at=as_utc(task.updated_at),
    )


def _to_execution_item(execution) -> TaskExecutionItem:
    """执行记录领域模型→Schema

    时间字段统一经 as_utc 补UTC标识(详见 as_utc 文档)。
    """
    return TaskExecutionItem(
        execution_id=execution.id,
        task_id=execution.task_id,
        task_type=execution.task_type,
        task_name=execution.task_name,
        session_id=execution.session_id,
        trigger_type=execution.trigger_type,
        status=execution.status,
        message_snapshot=execution.message_snapshot,
        attachments_snapshot=execution.attachments_snapshot,
        error=execution.error,
        started_at=as_utc(execution.started_at),
        finished_at=as_utc(execution.finished_at),
        created_at=as_utc(execution.created_at),
    )


@router.post(
    path="",
    response_model=Response[CreateTaskResponse],
    summary="创建模板任务",
)
async def create_template_task(
        request: TemplateTaskCreateRequest,
        current_user_id: str = Depends(get_current_user_id),
        service: AutomationService = Depends(get_automation_service),
) -> Response[CreateTaskResponse]:
    """创建模板任务

    Args:
        request: 请求对象
        current_user_id: 当前用户 ID
        service: 服务对象
    """
    task = await service.create_template_task(
        user_id=current_user_id,
        name=request.name,
        message=request.message,
        attachments=request.attachments,
        description=request.description,
    )
    return Response.success(msg="创建模板任务成功", data=CreateTaskResponse(task_id=task.id))


@router.get(
    path="",
    response_model=Response[ListTemplateTaskResponse],
    summary="我的模板任务列表",
)
async def list_template_tasks(
        current_user_id: str = Depends(get_current_user_id),
        service: AutomationService = Depends(get_automation_service),
) -> Response[ListTemplateTaskResponse]:
    """列出模板任务

    Args:
        current_user_id: 当前用户 ID
        service: 服务对象
    """
    tasks = await service.list_template_tasks(current_user_id)
    return Response.success(
        data=ListTemplateTaskResponse(tasks=[_to_task_item(t) for t in tasks])
    )


@router.get(
    path="/{task_id}",
    response_model=Response[TemplateTaskItem],
    summary="模板任务详情",
)
async def get_template_task(
        task_id: str,
        current_user_id: str = Depends(get_current_user_id),
        service: AutomationService = Depends(get_automation_service),
) -> Response[TemplateTaskItem]:
    """获取模板任务

    Args:
        task_id: 任务 ID
        current_user_id: 当前用户 ID
        service: 服务对象
    """
    task = await service.get_template_task(current_user_id, task_id)
    return Response.success(data=_to_task_item(task))


@router.post(
    path="/{task_id}/update",
    response_model=Response[TemplateTaskItem],
    summary="更新模板任务",
)
async def update_template_task(
        task_id: str,
        request: TemplateTaskUpdateRequest,
        current_user_id: str = Depends(get_current_user_id),
        service: AutomationService = Depends(get_automation_service),
) -> Response[TemplateTaskItem]:
    """更新模板任务

    Args:
        task_id: 任务 ID
        request: 请求对象
        current_user_id: 当前用户 ID
        service: 服务对象
    """
    updates = {k: v for k, v in request.model_dump().items() if v is not None}
    task = await service.update_template_task(current_user_id, task_id, **updates)
    return Response.success(msg="更新模板任务成功", data=_to_task_item(task))


@router.post(
    path="/{task_id}/trigger",
    response_model=Response[TriggerTaskResponse],
    summary="触发模板任务执行",
    description="支持message_override/attachments_override覆盖模板默认值。返回session_id, 前端据此跳转会话页。",
)
async def trigger_template_task(
        task_id: str,
        request: TemplateTaskTriggerRequest,
        current_user_id: str = Depends(get_current_user_id),
        service: AutomationService = Depends(get_automation_service),
) -> Response[TriggerTaskResponse]:
    """触发模板任务

    Args:
        task_id: 任务 ID
        request: 请求对象
        current_user_id: 当前用户 ID
        service: 服务对象
    """
    execution = await service.trigger_template_task(
        current_user_id, task_id,
        message_override=request.message_override,
        attachments_override=request.attachments_override,
    )
    return Response.success(
        msg="模板任务已触发",
        data=TriggerTaskResponse(
            execution_id=execution.id,
            session_id=execution.session_id,
            status=execution.status.value,
        ),
    )


@router.post(
    path="/{task_id}/delete",
    response_model=Response,
    summary="删除模板任务",
    description="级联删除执行历史, 不影响已生成的会话。",
)
async def delete_template_task(
        task_id: str,
        current_user_id: str = Depends(get_current_user_id),
        service: AutomationService = Depends(get_automation_service),
) -> Response:
    """删除模板任务

    Args:
        task_id: 任务 ID
        current_user_id: 当前用户 ID
        service: 服务对象
    """
    await service.delete_template_task(current_user_id, task_id)
    return Response.success(msg="删除模板任务成功")


@router.get(
    path="/{task_id}/executions",
    response_model=Response[ListTaskExecutionResponse],
    summary="该模板任务的执行历史",
)
async def list_template_task_executions(
        task_id: str,
        limit: int = Query(default=50, ge=1, le=500),
        current_user_id: str = Depends(get_current_user_id),
        service: AutomationService = Depends(get_automation_service),
) -> Response[ListTaskExecutionResponse]:
    """列出模板任务执行记录

    Args:
        task_id: 任务 ID
        limit: 数量上限
        current_user_id: 当前用户 ID
        service: 服务对象
    """
    executions = await service.list_task_executions(
        current_user_id, task_id, TaskType.TEMPLATE, limit,
    )
    return Response.success(
        data=ListTaskExecutionResponse(
            executions=[_to_execution_item(e) for e in executions]
        )
    )