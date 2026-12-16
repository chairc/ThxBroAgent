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

"""Q5例程路由 - 从会话蒸馏创建/列表/详情/更新/启停/删除

路由前缀: /routines, tags=["例程模块"]
鉴权: 全部端点 Depends(get_current_user_id), 服务层归属校验(404防枚举)
"""
import logging

from fastapi import APIRouter, Depends

from app.application.automation.routines.service import RoutineService
from app.core.security import get_current_user_id
from app.interfaces.schemas import Response, as_utc
from app.interfaces.schemas.automation.routine import (
    CreateRoutineResponse,
    RoutineCreateFromSessionRequest,
    ListRoutineResponse,
    RoutineItem,
    RoutineSlotSchema,
    RoutineUpdateRequest,
)
from app.bootstrap.wiring.automation import get_routine_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/routines", tags=["例程模块"])


def _to_item(routine, binding_count: int = 0) -> RoutineItem:
    """例程领域模型→列表条目Schema"""
    return RoutineItem(
        routine_id=routine.id,
        name=routine.name,
        description=routine.description,
        template=routine.template,
        slots=[RoutineSlotSchema.model_validate(s.model_dump()) for s in routine.slots],
        steps_digest=routine.steps_digest,
        source_session_id=routine.source_session_id,
        enabled=routine.enabled,
        version=routine.version,
        task_binding_count=binding_count,
        created_at=as_utc(routine.created_at),
        updated_at=as_utc(routine.updated_at),
    )


@router.post(
    path="/from-session",
    response_model=Response[CreateRoutineResponse],
    summary="从既有会话蒸馏创建例程",
    description="读取会话末段对话轨迹,经轻量LLM泛化为参数化任务模板({{槽位}});蒸馏失败降级原文模板。",
)
async def create_routine_from_session(
        request: RoutineCreateFromSessionRequest,
        current_user_id: str = Depends(get_current_user_id),
        service: RoutineService = Depends(get_routine_service),
) -> Response[CreateRoutineResponse]:
    """从会话创建例行任务

    Args:
        request: 请求对象
        current_user_id: 当前用户 ID
        service: 服务对象
    """
    routine = await service.create_from_session(
        current_user_id, request.session_id, request.name,
    )
    return Response.success(
        msg="例程创建成功",
        data=CreateRoutineResponse(routine_id=routine.id),
    )


@router.get(
    path="",
    response_model=Response[ListRoutineResponse],
    summary="我的例程列表",
)
async def list_routines(
        current_user_id: str = Depends(get_current_user_id),
        service: RoutineService = Depends(get_routine_service),
) -> Response[ListRoutineResponse]:
    """列出例行任务

    Args:
        current_user_id: 当前用户 ID
        service: 服务对象
    """
    routines = await service.list_routines(current_user_id)
    items = []
    for routine in routines:
        bindings = await service.count_task_bindings(current_user_id, routine.id)
        items.append(_to_item(routine, bindings))
    return Response.success(data=ListRoutineResponse(routines=items))


@router.get(
    path="/{routine_id}",
    response_model=Response[RoutineItem],
    summary="例程详情",
)
async def get_routine(
        routine_id: str,
        current_user_id: str = Depends(get_current_user_id),
        service: RoutineService = Depends(get_routine_service),
) -> Response[RoutineItem]:
    """获取例行任务

    Args:
        routine_id: 例行任务 ID
        current_user_id: 当前用户 ID
        service: 服务对象
    """
    routine = await service.get_routine(current_user_id, routine_id)
    bindings = await service.count_task_bindings(current_user_id, routine_id)
    return Response.success(data=_to_item(routine, bindings))


@router.post(
    path="/{routine_id}/update",
    response_model=Response[RoutineItem],
    summary="更新例程(模板/槽位变更递增version)",
)
async def update_routine(
        routine_id: str,
        request: RoutineUpdateRequest,
        current_user_id: str = Depends(get_current_user_id),
        service: RoutineService = Depends(get_routine_service),
) -> Response[RoutineItem]:
    """更新例行任务

    Args:
        routine_id: 例行任务 ID
        request: 请求对象
        current_user_id: 当前用户 ID
        service: 服务对象
    """
    updates = {
        k: ([s.model_dump() for s in v] if k == "slots" and v is not None else v)
        for k, v in request.model_dump().items()
        if v is not None
    }
    routine = await service.update_routine(current_user_id, routine_id, **updates)
    bindings = await service.count_task_bindings(current_user_id, routine_id)
    return Response.success(msg="更新例程成功", data=_to_item(routine, bindings))


@router.post(
    path="/{routine_id}/enable",
    response_model=Response,
    summary="启用例程",
)
async def enable_routine(
        routine_id: str,
        current_user_id: str = Depends(get_current_user_id),
        service: RoutineService = Depends(get_routine_service),
) -> Response:
    """启用例行任务

    Args:
        routine_id: 例行任务 ID
        current_user_id: 当前用户 ID
        service: 服务对象
    """
    await service.update_routine(current_user_id, routine_id, enabled=True)
    return Response.success(msg="启用例程成功")


@router.post(
    path="/{routine_id}/disable",
    response_model=Response,
    summary="停用例程(绑定任务触发降级静态指令)",
)
async def disable_routine(
        routine_id: str,
        current_user_id: str = Depends(get_current_user_id),
        service: RoutineService = Depends(get_routine_service),
) -> Response:
    """禁用例行任务

    Args:
        routine_id: 例行任务 ID
        current_user_id: 当前用户 ID
        service: 服务对象
    """
    await service.update_routine(current_user_id, routine_id, enabled=False)
    return Response.success(msg="停用例程成功")


@router.delete(
    path="/{routine_id}",
    response_model=Response,
    summary="删除例程(有任务绑定时拒绝)",
)
async def delete_routine(
        routine_id: str,
        current_user_id: str = Depends(get_current_user_id),
        service: RoutineService = Depends(get_routine_service),
) -> Response:
    """删除例行任务

    Args:
        routine_id: 例行任务 ID
        current_user_id: 当前用户 ID
        service: 服务对象
    """
    await service.delete_routine(current_user_id, routine_id)
    return Response.success(msg="删除例程成功")