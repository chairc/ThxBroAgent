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

"""用户端套餐积分路由（登录即可，只返回本人数据）。

- GET /summary：套餐状态、额度来源与剩余、有效期、可对话状态
- GET /ledger：本人积分流水
- GET /usage：本人每轮 token 消耗明细与汇总
- GET /plans：可升级的公开计划
- POST /recharge：充值积分（内部入账）
- POST /upgrade：升级个人套餐（切换订阅并发放新周期额度）
"""
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from app.bootstrap.wiring.subscription import get_credit_service
from app.core.security import get_current_user_id
from app.interfaces.http.dependencies import (
    require_credits_recharge_enabled_optional,
    require_credits_user_subscription_enabled,
)
from app.interfaces.schemas.base import Response

router = APIRouter(prefix="/user-subscription", tags=["用户套餐积分"])


class RechargeRequest(BaseModel):
    """充值积分请求"""
    amount: float = 0.0
    payment_channel: Optional[str] = None


class UpgradeRequest(BaseModel):
    """套餐升级请求"""
    plan_key: str = ""


@router.get(
    path="/summary",
    response_model=Response[Dict],
    summary="我的套餐积分摘要",
    description="返回套餐状态、额度来源与剩余、有效期、可对话状态",
)
async def get_summary(
        _flag: None = Depends(require_credits_user_subscription_enabled),
        user_id: str = Depends(get_current_user_id),
        credit_service: Any = Depends(get_credit_service),
) -> Response[Dict]:
    """查询本人套餐积分摘要

    Args:
        _flag: 开关守卫
        user_id: 当前用户 ID
        credit_service: 积分服务
    """
    return Response.success(data=await credit_service.summary(user_id))


@router.get(
    path="/ledger",
    response_model=Response[Dict],
    summary="我的积分流水",
    description="分页返回本人积分流水",
)
async def get_ledger(
        page: int = Query(1, ge=1, description="页码"),
        page_size: int = Query(20, ge=1, le=100, description="每页数量"),
        _flag: None = Depends(require_credits_user_subscription_enabled),
        user_id: str = Depends(get_current_user_id),
        credit_service: Any = Depends(get_credit_service),
) -> Response[Dict]:
    """查询本人积分流水

    Args:
        page: 页码
        page_size: 每页数量
        _flag: 开关守卫
        user_id: 当前用户 ID
        credit_service: 积分服务
    """
    return Response.success(
        data=await credit_service.list_ledger(user_id, page=page, page_size=page_size),
    )


@router.get(
    path="/plans",
    response_model=Response[Dict],
    summary="可升级的公开计划",
    description="返回可升级的公开计划列表（仅 personal/both 且 active）",
)
async def list_plans(
        _flag: None = Depends(require_credits_user_subscription_enabled),
        user_id: str = Depends(get_current_user_id),
        credit_service: Any = Depends(get_credit_service),
) -> Response[Dict]:
    """查询可升级计划

    Args:
        _flag: 开关守卫
        user_id: 当前用户 ID（仅用于鉴权）
        credit_service: 积分服务
    """
    del user_id
    return Response.success(data={"plans": await credit_service.list_user_plans()})


@router.get(
    path="/usage",
    response_model=Response[Dict],
    summary="我的每轮 token 用量",
    description="分页返回本人每轮 token 消耗与积分扣费明细及维度汇总",
)
async def get_usage(
        page: int = Query(1, ge=1, description="页码"),
        page_size: int = Query(20, ge=1, le=100, description="每页数量"),
        _flag: None = Depends(require_credits_user_subscription_enabled),
        user_id: str = Depends(get_current_user_id),
        credit_service: Any = Depends(get_credit_service),
) -> Response[Dict]:
    """查询本人每轮 token 用量

    Args:
        page: 页码
        page_size: 每页数量
        _flag: 开关守卫
        user_id: 当前用户 ID
        credit_service: 积分服务
    """
    return Response.success(
        data=await credit_service.list_usage(user_id, page=page, page_size=page_size),
    )


@router.post(
    path="/recharge",
    response_model=Response[Dict],
    summary="充值积分",
    description="输入充值数量后立即入账积分并写入积分流水",
)
async def recharge(
        request: RechargeRequest,
        _flag: None = Depends(require_credits_recharge_enabled_optional),
        user_id: str = Depends(get_current_user_id),
        credit_service: Any = Depends(get_credit_service),
) -> Response[Dict]:
    """充值积分

    Args:
        request: 充值请求
        _flag: 开关守卫
        user_id: 当前用户 ID
        credit_service: 积分服务
    """
    result = await credit_service.recharge_credits(
        user_id, request.amount, payment_channel=request.payment_channel,
    )
    return Response.success(data=result, msg="Credits recharged")


@router.post(
    path="/upgrade",
    response_model=Response[Dict],
    summary="升级套餐",
    description="切换到更高档位的公开个人套餐，并发放新周期套餐额度",
)
async def upgrade(
        request: UpgradeRequest,
        _flag: None = Depends(require_credits_recharge_enabled_optional),
        user_id: str = Depends(get_current_user_id),
        credit_service: Any = Depends(get_credit_service),
) -> Response[Dict]:
    """升级套餐

    Args:
        request: 升级请求
        _flag: 开关守卫
        user_id: 当前用户 ID
        credit_service: 积分服务
    """
    result = await credit_service.upgrade_plan(user_id, request.plan_key)
    return Response.success(data=result, msg="Plan upgraded")
