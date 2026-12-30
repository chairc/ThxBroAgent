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

"""任务执行历史路由 - 全局执行历史/执行详情

路由前缀: /task-executions, tags=["任务执行模块"]
鉴权: 全部端点 Depends(get_current_user_id), 仓储层带user_id过滤(§2.8)
"""
import logging
from typing import Optional, Dict

from fastapi import APIRouter, Depends, Query

from app.application.automation.service import AutomationService
from app.core.security import get_current_user_id
from app.interfaces.http.dependencies import get_request_locale
from app.domain.automation.models.automation import TaskType
from app.interfaces.schemas import Response
from app.interfaces.schemas.automation.automation import (
    ListTaskExecutionResponse,
    TaskExecutionItem,
    ExecutionPaginationMeta,
)
from app.interfaces.http.automation.execution_item import to_execution_item
from app.bootstrap.wiring.automation import get_automation_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/task-executions", tags=["任务执行模块"])


@router.get(
    path="",
    response_model=Response[ListTaskExecutionResponse],
    summary="全局执行历史",
    description="按started_at倒序, 支持task_type/task_id/status/trigger_type/task_name过滤, 支持分页。",
)
async def list_executions(
        task_type: Optional[str] = Query(default=None, description="过滤: scheduled/template"),
        task_id: Optional[str] = Query(default=None, description="过滤: 指定任务id"),
        status: Optional[str] = Query(default=None, description="过滤: running/success/failed/waiting"),
        trigger_type: Optional[str] = Query(default=None, description="过滤: automatic(非手动)/schedule/manual/webhook/mcp_event"),
        task_name: Optional[str] = Query(default=None, description="按任务名模糊搜索"),
        page: int = Query(default=1, ge=1, description="页码(从1开始)"),
        page_size: int = Query(default=20, ge=1, le=100, description="每页数量(1-100)"),
        current_user_id: str = Depends(get_current_user_id),
        service: AutomationService = Depends(get_automation_service),
        locale: str = Depends(get_request_locale),
) -> Response[ListTaskExecutionResponse]:
    # task_id + task_type 同时指定: 走任务级查询(含任务表归属校验, 不分页)
    # 其他情况: 走分页查询(支持task_name搜索)
    """列出执行记录

    Args:
        task_type: 任务类型
        task_id: 任务 ID
        status: 状态
        trigger_type: 触发类型
        task_name: 任务名称
        page: 页码
        page_size: 每页数量
        current_user_id: 当前用户 ID
        service: 服务对象
    """
    if task_id and task_type:
        t_type = TaskType(task_type)
        executions = await service.list_task_executions(
            current_user_id, task_id, t_type, page_size, status=status, trigger_type=trigger_type,
        )
        return Response.success(
            data=ListTaskExecutionResponse(
                executions=[to_execution_item(e, locale) for e in executions]
            )
        )
    # 分页查询(支持task_name模糊搜索)
    executions, total = await service.list_user_executions_paginated(
        current_user_id, page, page_size,
        status=status, trigger_type=trigger_type, task_id=task_id, task_name=task_name,
    )
    total_pages = (total + page_size - 1) // page_size if page_size > 0 else 0
    return Response.success(
        data=ListTaskExecutionResponse(
            executions=[to_execution_item(e, locale) for e in executions],
            pagination=ExecutionPaginationMeta(
                page=page, page_size=page_size, total=total, total_pages=total_pages,
            ),
        )
    )


@router.get(
    path="/{execution_id}",
    response_model=Response[TaskExecutionItem],
    summary="执行详情",
)
async def get_execution(
        execution_id: str,
        current_user_id: str = Depends(get_current_user_id),
        service: AutomationService = Depends(get_automation_service),
        locale: str = Depends(get_request_locale),
) -> Response[TaskExecutionItem]:
    """获取执行

    Args:
        execution_id: 执行 ID
        current_user_id: 当前用户 ID
        service: 服务对象
        locale: 请求语言（失败原因按此渲染）
    """
    execution = await service.get_execution(current_user_id, execution_id)
    return Response.success(data=to_execution_item(execution, locale))


@router.delete(
    path="/{execution_id}",
    response_model=Response[Optional[Dict]],
    summary="删除执行记录",
    description="删除单条执行记录(含归属校验, 不存在/非属主→404)。",
)
async def delete_execution(
        execution_id: str,
        current_user_id: str = Depends(get_current_user_id),
        service: AutomationService = Depends(get_automation_service),
) -> Response[Optional[Dict]]:
    """删除执行

    Args:
        execution_id: 执行 ID
        current_user_id: 当前用户 ID
        service: 服务对象
    """
    await service.delete_execution(current_user_id, execution_id)
    return Response.success(msg="删除成功")