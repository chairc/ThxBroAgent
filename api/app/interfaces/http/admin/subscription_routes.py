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

"""订阅计划路由（按 billing.plan.manage 判定，受 SUBSCRIPTION_PLAN_ENABLED 开关保护）。

计划只承载权益（配额与能力上限），不产出权限码；
订阅主体可为用户或组织，组织订阅在解析时优先于用户订阅。
"""
import logging

from fastapi import APIRouter, Depends

from app.application.admin.models import (
    AdminPlanItem,
    AdminPlanListResponse,
    AdminSubscriptionItem,
    AssignSubscriptionRequest,
    UpdatePlanRequest,
)
from app.application.admin.service import AdminService
from app.bootstrap.wiring.admin import get_admin_service
from app.domain.identity.models.user import User
from app.interfaces.http.dependencies import (
    get_current_user,
    require_subscription_plan_enabled,
)
from app.interfaces.schemas.base import Response

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin", tags=["系统管理"])


@router.get(
    path="/plans",
    response_model=Response[AdminPlanListResponse],
    summary="订阅计划列表",
    description="返回全部计划与权益矩阵，按档位排序",
)
async def list_plans(
        _flag: None = Depends(require_subscription_plan_enabled),
        admin_service: AdminService = Depends(get_admin_service),
) -> Response[AdminPlanListResponse]:
    """查询订阅计划列表

    Args:
        _flag: 开关守卫
        admin_service: 管理服务
    """
    plans = await admin_service.list_plans()
    return Response.success(data=AdminPlanListResponse(plans=plans))


@router.put(
    path="/plans/{plan_key}",
    response_model=Response[AdminPlanItem],
    summary="更新订阅计划",
    description="更新名称、描述、可见性与权益；权益非标量值会被拒绝",
)
async def update_plan(
        plan_key: str,
        request: UpdatePlanRequest,
        _flag: None = Depends(require_subscription_plan_enabled),
        admin_service: AdminService = Depends(get_admin_service),
) -> Response[AdminPlanItem]:
    """更新订阅计划

    Args:
        plan_key: 计划标识
        request: 更新请求
        _flag: 开关守卫
        admin_service: 管理服务
    """
    plan = await admin_service.update_plan(
        plan_key=plan_key,
        name=request.name,
        description=request.description,
        is_public=request.is_public,
        entitlements=request.entitlements,
    )
    return Response.success(data=plan, msg="Plan updated")


@router.put(
    path="/users/{user_id}/subscription",
    response_model=Response[AdminSubscriptionItem],
    summary="分配用户订阅",
    description="分配或变更用户订阅；同一用户仅保留一条生效订阅",
)
async def assign_user_subscription(
        user_id: str,
        request: AssignSubscriptionRequest,
        _flag: None = Depends(require_subscription_plan_enabled),
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(get_current_user),
) -> Response[AdminSubscriptionItem]:
    """分配用户订阅

    Args:
        user_id: 用户 ID
        request: 订阅请求
        _flag: 开关守卫
        admin_service: 管理服务
        current_user: 当前用户
    """
    subscription = await admin_service.assign_user_subscription(
        user_id=user_id,
        plan_key=request.plan_key,
        current_period_end=request.current_period_end,
        operator_id=current_user.id,
    )
    return Response.success(data=subscription, msg="Subscription updated")


@router.put(
    path="/organizations/{org_id}/subscription",
    response_model=Response[AdminSubscriptionItem],
    summary="分配组织订阅",
    description="分配或变更组织订阅；组织订阅在权益解析时优先于用户订阅",
)
async def assign_organization_subscription(
        org_id: str,
        request: AssignSubscriptionRequest,
        _flag: None = Depends(require_subscription_plan_enabled),
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(get_current_user),
) -> Response[AdminSubscriptionItem]:
    """分配组织订阅

    Args:
        org_id: 组织 ID
        request: 订阅请求
        _flag: 开关守卫
        admin_service: 管理服务
        current_user: 当前用户
    """
    subscription = await admin_service.assign_organization_subscription(
        org_id=org_id,
        plan_key=request.plan_key,
        current_period_end=request.current_period_end,
        operator_id=current_user.id,
    )
    return Response.success(data=subscription, msg="Subscription updated")
