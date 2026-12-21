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

"""订阅计划与套餐积分路由（按 billing.plan.manage 判定）。

计划只承载权益（配额与能力上限），不产出权限码；
订阅主体可为用户或组织，组织订阅在解析时优先于用户订阅。
"""
import logging

from fastapi import APIRouter, Depends, Query

from app.application.admin.models import (
    AdjustCreditsRequest,
    AdminCancelSubscriptionResult,
    AdminPlanItem,
    AdminPlanListResponse,
    AdminSubscriptionItem,
    AssignSubscriptionRequest,
    CreatePlanRequest,
    CreditGrantListResponse,
    CreditGrantResult,
    CreditPricingRequest,
    CreditPricingResponse,
    GrantCreditsRequest,
    UpdatePlanRequest,
)
from app.application.admin.service import AdminService
from app.bootstrap.wiring.admin import get_admin_service
from app.domain.identity.models.user import User
from app.interfaces.http.dependencies import (
    get_current_user,
    require_credits_admin_enabled,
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


@router.post(
    path="/plans",
    response_model=Response[AdminPlanItem],
    summary="新建订阅计划",
    description="按个人/组织类别新建计划；类别仅接受 personal / organization",
)
async def create_plan(
        request: CreatePlanRequest,
        _flag: None = Depends(require_subscription_plan_enabled),
        admin_service: AdminService = Depends(get_admin_service),
) -> Response[AdminPlanItem]:
    """新建订阅计划

    Args:
        request: 新建请求
        _flag: 开关守卫
        admin_service: 管理服务
    """
    plan = await admin_service.create_plan(
        name=request.name,
        scope=request.scope,
        description=request.description,
        rank=request.rank,
        is_public=request.is_public,
        is_default=request.is_default,
        entitlements=request.entitlements,
    )
    return Response.success(data=plan, msg="Plan created")


@router.put(
    path="/plans/{plan_key}",
    response_model=Response[AdminPlanItem],
    summary="更新订阅计划",
    description="更新名称、描述、可见性、类别、状态与权益；权益非标量值会被拒绝",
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
        rank=request.rank,
        is_public=request.is_public,
        entitlements=request.entitlements,
        scope=request.scope,
        status=request.status,
    )
    return Response.success(data=plan, msg="Plan updated")


@router.delete(
    path="/plans/{plan_key}",
    response_model=Response[dict],
    summary="删除订阅计划",
    description="删除未被订阅引用且非默认的计划；权益随计划级联删除",
)
async def delete_plan(
        plan_key: str,
        _flag: None = Depends(require_subscription_plan_enabled),
        admin_service: AdminService = Depends(get_admin_service),
) -> Response[dict]:
    """删除订阅计划

    Args:
        plan_key: 计划标识
        _flag: 开关守卫
        admin_service: 管理服务
    """
    await admin_service.delete_plan(plan_key)
    return Response.success(msg="Plan deleted")


@router.post(
    path="/plans/{plan_key}/credits",
    response_model=Response[CreditGrantResult],
    summary="管理员发放额度",
    description="向指定用户或组织发放额度；计划标识仅作来源关联",
)
async def grant_plan_credits(
        plan_key: str,
        request: GrantCreditsRequest,
        _flag: None = Depends(require_credits_admin_enabled),
        admin_service: AdminService = Depends(get_admin_service),
) -> Response[CreditGrantResult]:
    """管理员发放额度

    Args:
        plan_key: 计划标识（来源关联）
        request: 发放请求
        _flag: 开关守卫
        admin_service: 管理服务
    """
    result = await admin_service.grant_credits(
        owner_type=request.owner_type,
        owner_id=request.owner_id,
        amount=request.amount,
        reason=request.reason,
        plan_key=request.plan_key or plan_key,
        period_start=request.period_start,
        period_end=request.period_end,
        source_ref=request.source_ref,
    )
    return Response.success(data=result, msg="Credits granted")


@router.get(
    path="/plans/{plan_key}/credits",
    response_model=Response[CreditGrantListResponse],
    summary="查询主体在指定计划下的额度",
    description="按主体查询额度授予与消耗汇总",
)
async def list_plan_credits(
        plan_key: str,
        owner_type: str = Query(..., description="归属主体类型(user/org)"),
        owner_id: str = Query(..., min_length=1, description="归属主体ID"),
        _flag: None = Depends(require_credits_admin_enabled),
        admin_service: AdminService = Depends(get_admin_service),
) -> Response[CreditGrantListResponse]:
    """查询额度授予

    Args:
        plan_key: 计划标识
        owner_type: 主体类型
        owner_id: 主体 ID
        _flag: 开关守卫
        admin_service: 管理服务
    """
    result = await admin_service.list_plan_credits(plan_key, owner_type, owner_id)
    return Response.success(data=result)


@router.post(
    path="/credits/adjust",
    response_model=Response[CreditGrantResult],
    summary="管理员调整额度",
    description="正数发放，负数回收（仅积分段）",
)
async def adjust_credits(
        request: AdjustCreditsRequest,
        _flag: None = Depends(require_credits_admin_enabled),
        admin_service: AdminService = Depends(get_admin_service),
) -> Response[CreditGrantResult]:
    """管理员调整额度

    Args:
        request: 调整请求
        _flag: 开关守卫
        admin_service: 管理服务
    """
    result = await admin_service.adjust_credits(
        owner_type=request.owner_type,
        owner_id=request.owner_id,
        amount=request.amount,
        reason=request.reason,
        source_ref=request.source_ref,
    )
    return Response.success(data=result, msg="Credits adjusted")


@router.get(
    path="/credits/pricing",
    response_model=Response[CreditPricingResponse],
    summary="读取积分定价配置",
    description="全局默认换算率、模型倍率、功能倍率与缓存 token 权重",
)
async def get_credit_pricing(
        _flag: None = Depends(require_credits_admin_enabled),
        admin_service: AdminService = Depends(get_admin_service),
) -> Response[CreditPricingResponse]:
    """读取积分定价配置

    Args:
        _flag: 开关守卫
        admin_service: 管理服务
    """
    pricing = await admin_service.get_credit_pricing()
    return Response.success(data=CreditPricingResponse(**pricing))


@router.put(
    path="/credits/pricing",
    response_model=Response[CreditPricingResponse],
    summary="保存积分定价配置",
    description="全量保存定价配置；非法取值会被拒绝",
)
async def update_credit_pricing(
        request: CreditPricingRequest,
        _flag: None = Depends(require_credits_admin_enabled),
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(get_current_user),
) -> Response[CreditPricingResponse]:
    """保存积分定价配置

    Args:
        request: 定价请求
        _flag: 开关守卫
        admin_service: 管理服务
        current_user: 当前用户
    """
    pricing = await admin_service.update_credit_pricing(
        request.model_dump(), operator_id=current_user.id,
    )
    return Response.success(data=CreditPricingResponse(**pricing), msg="Pricing updated")


@router.get(
    path="/credits/usage",
    response_model=Response[dict],
    summary="按用户或组织查询每轮 token 用量",
    description="按主体维度分页返回本轮 token 消耗与积分扣费明细及汇总",
)
async def get_credit_usage(
        owner_type: str = Query(..., description="主体类型(user/org)"),
        owner_id: str = Query(..., min_length=1, description="主体ID"),
        page: int = Query(1, ge=1, description="页码"),
        page_size: int = Query(20, ge=1, le=100, description="每页数量"),
        _flag: None = Depends(require_subscription_plan_enabled),
        admin_service: AdminService = Depends(get_admin_service),
) -> Response[dict]:
    """查询用户/组织维度每轮 token 用量

    Args:
        owner_type: 主体类型（user/org）
        owner_id: 主体 ID
        page: 页码
        page_size: 每页数量
        _flag: 开关守卫
        admin_service: 管理服务
    """
    result = await admin_service.get_credit_usage(
        owner_type, owner_id, page=page, page_size=page_size,
    )
    return Response.success(data=result)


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


@router.delete(
    path="/users/{user_id}/subscription",
    response_model=Response[AdminCancelSubscriptionResult],
    summary="取消用户套餐",
    description="取消用户当前生效套餐：订阅置为 canceled、有效期截止、周期额度作废并记录审计日志",
)
async def cancel_user_subscription(
        user_id: str,
        _flag: None = Depends(require_subscription_plan_enabled),
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(get_current_user),
) -> Response[AdminCancelSubscriptionResult]:
    """取消用户套餐

    Args:
        user_id: 用户 ID
        _flag: 开关守卫
        admin_service: 管理服务
        current_user: 当前用户
    """
    result = await admin_service.cancel_user_subscription(
        user_id=user_id, operator=current_user,
    )
    return Response.success(data=result, msg="Subscription canceled")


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
