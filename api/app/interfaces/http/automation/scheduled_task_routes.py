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

"""定时任务路由 - CRUD/启停/手动触发/执行历史

路由前缀: /scheduled-tasks, tags=["定时任务模块"]
鉴权: 全部端点 Depends(get_current_user_id), 仓储层带user_id过滤(§2.8)
"""
import logging

from fastapi import APIRouter, Depends, Query

from app.application.automation.service import AutomationService
from app.core.security import get_current_user_id
from app.interfaces.schemas import Response, as_utc, as_task_local
from app.interfaces.schemas.automation.automation import (
    ScheduledTaskCreateRequest,
    ScheduledTaskUpdateRequest,
    ScheduledTaskItem,
    ListScheduledTaskResponse,
    CreateTaskResponse,
    TriggerTaskResponse,
    ListTaskExecutionResponse,
    TaskExecutionItem,
)
from app.bootstrap.wiring.automation import get_automation_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/scheduled-tasks", tags=["定时任务模块"])


def _to_task_item(task) -> ScheduledTaskItem:
    """定时任务领域模型→列表条目Schema

    落库约定分两类, 序列化方式必须区分(否则前端显示恒差一个时区偏移):
    - run_at / next_run_at: 任务时区本地墙上时间 → as_task_local 补任务时区标识
    - last_run_at / created_at / updated_at: 容器/DB时钟(UTC) → as_utc 补UTC标识
    """
    return ScheduledTaskItem(
        task_id=task.id,
        name=task.name,
        message=task.message,
        attachments=task.attachments,
        schedule_type=task.schedule_type,
        time_of_day=task.time_of_day,
        weekdays=task.weekdays,
        day_of_month=task.day_of_month,
        run_at=as_task_local(task.run_at, task.timezone),
        cron_expression=task.cron_expression,
        timezone=task.timezone,
        execution_env=task.execution_env,
        enabled=task.enabled,
        # Q4事件触发: 仅webhook类型透出密钥与入口URL(属主JWT鉴权下返回)
        webhook_secret=task.webhook_secret,
        webhook_url=(
            f"/api/automation/webhook/{task.id}"
            if task.schedule_type and task.schedule_type.value == "webhook" else None
        ),
        # Q4-B3事件直通: 直通会话ID透出(仅事件类型有值,空=每次触发新建会话)
        webhook_direct_session_id=task.webhook_direct_session_id,
        # Q4事件过滤与MCP事件订阅配置
        quiet_hours_start=task.quiet_hours_start,
        quiet_hours_end=task.quiet_hours_end,
        webhook_allowed_cidrs=task.webhook_allowed_cidrs,
        mcp_server_name=task.mcp_server_name,
        mcp_event_methods=task.mcp_event_methods,
        mcp_event_keyword=task.mcp_event_keyword,
        # Q5例程绑定: 透出绑定例程ID(空=普通静态指令任务)
        routine_id=task.routine_id,
        next_run_at=as_task_local(task.next_run_at, task.timezone),
        last_run_at=as_utc(task.last_run_at),
        created_at=as_utc(task.created_at),
        updated_at=as_utc(task.updated_at),
    )


@router.post(
    path="",
    response_model=Response[CreateTaskResponse],
    summary="创建定时任务",
)
async def create_scheduled_task(
        request: ScheduledTaskCreateRequest,
        current_user_id: str = Depends(get_current_user_id),
        service: AutomationService = Depends(get_automation_service),
) -> Response[CreateTaskResponse]:
    """创建已调度任务

    Args:
        request: 请求对象
        current_user_id: 当前用户 ID
        service: 服务对象
    """
    task = await service.create_scheduled_task(
        user_id=current_user_id,
        name=request.name,
        message=request.message,
        attachments=request.attachments,
        schedule_type=request.schedule_type,
        time_of_day=request.time_of_day,
        weekdays=request.weekdays,
        day_of_month=request.day_of_month,
        run_at=request.run_at,
        cron_expression=request.cron_expression,
        timezone=request.timezone,
        execution_env=request.execution_env,
        enabled=request.enabled,
        webhook_direct_session_id=request.webhook_direct_session_id,
        quiet_hours_start=request.quiet_hours_start,
        quiet_hours_end=request.quiet_hours_end,
        webhook_allowed_cidrs=request.webhook_allowed_cidrs,
        mcp_server_name=request.mcp_server_name,
        mcp_event_methods=request.mcp_event_methods,
        mcp_event_keyword=request.mcp_event_keyword,
        routine_id=request.routine_id,
    )
    return Response.success(msg="创建定时任务成功", data=CreateTaskResponse(task_id=task.id))


@router.get(
    path="",
    response_model=Response[ListScheduledTaskResponse],
    summary="我的定时任务列表",
)
async def list_scheduled_tasks(
        current_user_id: str = Depends(get_current_user_id),
        service: AutomationService = Depends(get_automation_service),
) -> Response[ListScheduledTaskResponse]:
    """列出已调度任务

    Args:
        current_user_id: 当前用户 ID
        service: 服务对象
    """
    tasks = await service.list_scheduled_tasks(current_user_id)
    return Response.success(
        data=ListScheduledTaskResponse(tasks=[_to_task_item(t) for t in tasks])
    )


@router.get(
    path="/{task_id}",
    response_model=Response[ScheduledTaskItem],
    summary="定时任务详情",
)
async def get_scheduled_task(
        task_id: str,
        current_user_id: str = Depends(get_current_user_id),
        service: AutomationService = Depends(get_automation_service),
) -> Response[ScheduledTaskItem]:
    """获取已调度任务

    Args:
        task_id: 任务 ID
        current_user_id: 当前用户 ID
        service: 服务对象
    """
    task = await service.get_scheduled_task(current_user_id, task_id)
    return Response.success(data=_to_task_item(task))


@router.post(
    path="/{task_id}/update",
    response_model=Response[ScheduledTaskItem],
    summary="更新定时任务",
)
async def update_scheduled_task(
        task_id: str,
        request: ScheduledTaskUpdateRequest,
        current_user_id: str = Depends(get_current_user_id),
        service: AutomationService = Depends(get_automation_service),
) -> Response[ScheduledTaskItem]:
    """更新已调度任务

    Args:
        task_id: 任务 ID
        request: 请求对象
        current_user_id: 当前用户 ID
        service: 服务对象
    """
    updates = request.model_dump(exclude_unset=True)
    task = await service.update_scheduled_task(current_user_id, task_id, **updates)
    return Response.success(msg="更新定时任务成功", data=_to_task_item(task))


@router.post(
    path="/{task_id}/enable",
    response_model=Response,
    summary="启用定时任务",
)
async def enable_scheduled_task(
        task_id: str,
        current_user_id: str = Depends(get_current_user_id),
        service: AutomationService = Depends(get_automation_service),
) -> Response:
    """启用已调度任务

    Args:
        task_id: 任务 ID
        current_user_id: 当前用户 ID
        service: 服务对象
    """
    await service.enable_scheduled_task(current_user_id, task_id)
    return Response.success(msg="启用定时任务成功")


@router.post(
    path="/{task_id}/disable",
    response_model=Response,
    summary="停用定时任务",
)
async def disable_scheduled_task(
        task_id: str,
        current_user_id: str = Depends(get_current_user_id),
        service: AutomationService = Depends(get_automation_service),
) -> Response:
    """禁用已调度任务

    Args:
        task_id: 任务 ID
        current_user_id: 当前用户 ID
        service: 服务对象
    """
    await service.disable_scheduled_task(current_user_id, task_id)
    return Response.success(msg="停用定时任务成功")


@router.post(
    path="/{task_id}/trigger",
    response_model=Response[TriggerTaskResponse],
    summary="手动立即执行定时任务",
    description="立即执行一次, 不影响既定排程。返回session_id, 前端据此跳转会话页实时观看。",
)
async def trigger_scheduled_task(
        task_id: str,
        current_user_id: str = Depends(get_current_user_id),
        service: AutomationService = Depends(get_automation_service),
) -> Response[TriggerTaskResponse]:
    """触发已调度任务

    Args:
        task_id: 任务 ID
        current_user_id: 当前用户 ID
        service: 服务对象
    """
    execution = await service.trigger_scheduled_task(current_user_id, task_id)
    return Response.success(
        msg="定时任务已触发",
        data=TriggerTaskResponse(
            execution_id=execution.id,
            session_id=execution.session_id,
            status=execution.status.value,
        ),
    )


@router.post(
    path="/{task_id}/delete",
    response_model=Response,
    summary="删除定时任务",
    description="级联删除执行历史, 移除调度job, 不影响已生成的会话。",
)
async def delete_scheduled_task(
        task_id: str,
        current_user_id: str = Depends(get_current_user_id),
        service: AutomationService = Depends(get_automation_service),
) -> Response:
    """删除已调度任务

    Args:
        task_id: 任务 ID
        current_user_id: 当前用户 ID
        service: 服务对象
    """
    await service.delete_scheduled_task(current_user_id, task_id)
    return Response.success(msg="删除定时任务成功")


@router.get(
    path="/{task_id}/executions",
    response_model=Response[ListTaskExecutionResponse],
    summary="该定时任务的执行历史",
)
async def list_scheduled_task_executions(
        task_id: str,
        limit: int = Query(default=50, ge=1, le=500),
        current_user_id: str = Depends(get_current_user_id),
        service: AutomationService = Depends(get_automation_service),
) -> Response[ListTaskExecutionResponse]:
    """列出已调度任务执行记录

    Args:
        task_id: 任务 ID
        limit: 数量上限
        current_user_id: 当前用户 ID
        service: 服务对象
    """
    from app.domain.automation.models.automation import TaskType
    executions = await service.list_task_executions(
        current_user_id, task_id, TaskType.SCHEDULED, limit,
    )
    return Response.success(
        data=ListTaskExecutionResponse(
            executions=[_to_execution_item(e) for e in executions]
        )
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