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

"""管理端订阅计划、订阅、积分与定价 DTO。"""
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class AdminPlanItem(BaseModel):
    """订阅计划项"""
    key: str = Field(..., description="计划标识")
    name: str = Field(..., description="计划名称")
    rank: int = Field(0, description="档位排序")
    description: str = Field("", description="计划描述")
    is_default: bool = Field(False, description="是否默认计划")
    is_public: bool = Field(True, description="是否对外可见")
    status: str = Field("active", description="计划状态")
    scope: str = Field("both", description="计划类别(personal/organization/both)")
    entitlements: Dict[str, Any] = Field(default_factory=dict, description="权益键值表")


class AdminPlanListResponse(BaseModel):
    """订阅计划列表响应"""
    plans: List[AdminPlanItem] = Field(default_factory=list)


class AdminSubscriptionItem(BaseModel):
    """订阅项"""
    subject_type: str = Field(..., description="主体类型(user/org)")
    subject_id: str = Field(..., description="主体ID")
    plan_key: str = Field(..., description="计划标识")
    status: str = Field(..., description="订阅状态")
    started_at: Optional[str] = Field(None, description="开始时间")
    current_period_end: Optional[str] = Field(None, description="当前周期结束时间")


class AdminCancelSubscriptionResult(BaseModel):
    """取消用户订阅结果"""
    subject_type: str = Field(..., description="主体类型")
    subject_id: str = Field(..., description="主体ID")
    plan_key: str = Field(..., description="被取消的计划标识")
    plan_name: Optional[str] = Field(None, description="被取消的计划名称")
    status: str = Field(..., description="取消后的订阅状态")
    canceled_at: Optional[str] = Field(None, description="取消时间")
    expired_grants: int = Field(0, description="作废的周期额度条数")


class UpdatePlanRequest(BaseModel):
    """更新计划请求(部分更新)"""
    name: Optional[str] = Field(None, min_length=1, max_length=64)
    description: Optional[str] = Field(None, max_length=1000)
    rank: Optional[int] = Field(None, description="档位排序")
    is_public: Optional[bool] = None
    scope: Optional[str] = Field(None, description="计划类别(personal/organization/both)")
    status: Optional[str] = Field(None, description="计划状态(active/disabled)")
    entitlements: Optional[Dict[str, Any]] = Field(
        None, description="权益键值表(全量覆盖,None=保持不变)",
    )


class CreatePlanRequest(BaseModel):
    """新建计划请求（类别仅允许 personal / organization；标识由后端生成）"""
    name: str = Field(..., min_length=1, max_length=64, description="计划名称")
    description: str = Field("", max_length=1000, description="计划描述")
    rank: int = Field(0, description="档位排序")
    scope: str = Field(..., description="计划类别(personal/organization)")
    is_public: bool = Field(True, description="是否对外可见")
    is_default: bool = Field(False, description="是否默认计划")
    entitlements: Dict[str, Any] = Field(default_factory=dict, description="权益键值表")


class GrantCreditsRequest(BaseModel):
    """管理员发放额度请求"""
    owner_type: str = Field(..., description="归属主体类型(user/org)")
    owner_id: str = Field(..., min_length=1, description="归属主体ID")
    amount: float = Field(..., gt=0, description="发放额度(支持两位小数)")
    reason: str = Field("", max_length=64, description="发放原因")
    plan_key: Optional[str] = Field(None, description="关联计划标识(可空)")
    period_start: Optional[str] = Field(None, description="生效开始时间(ISO8601,可空)")
    period_end: Optional[str] = Field(None, description="生效结束时间(ISO8601,可空)")
    source_ref: Optional[str] = Field(None, max_length=128, description="幂等外部引用")


class AdjustCreditsRequest(BaseModel):
    """管理员调整额度请求（正数发放，负数回收）"""
    owner_type: str = Field(..., description="归属主体类型(user/org)")
    owner_id: str = Field(..., min_length=1, description="归属主体ID")
    amount: float = Field(..., description="调整数量(正=发放,负=回收，支持两位小数)")
    reason: str = Field("", max_length=64, description="调整原因")
    source_ref: Optional[str] = Field(None, max_length=128, description="幂等外部引用")


class CreditGrantItem(BaseModel):
    """额度授予项"""
    grant_id: str
    owner_type: str
    owner_id: str
    source: str
    plan_key: Optional[str] = None
    amount: float
    consumed: float
    remaining: float
    status: str
    period_start: Optional[str] = None
    period_end: Optional[str] = None


class CreditGrantResult(BaseModel):
    """额度发放/调整结果"""
    grant_id: Optional[str] = None
    granted: float = 0.0
    adjusted: float = 0.0
    remaining: float = 0.0
    balance_after: float = 0.0
    period_start: Optional[str] = None
    period_end: Optional[str] = None


class CreditGrantListResponse(BaseModel):
    """额度授予列表响应"""
    grants: List[CreditGrantItem] = Field(default_factory=list)
    total_granted: float = 0.0
    total_consumed: float = 0.0
    total_remaining: float = 0.0


class CreditPricingRequest(BaseModel):
    """积分定价配置请求"""
    default_token_rate: int = Field(1000, description="全局默认换算率(每多少 token 记 1 积分)")
    model_multipliers: Dict[str, float] = Field(default_factory=dict, description="模型倍率")
    feature_multipliers: Dict[str, float] = Field(default_factory=dict, description="功能倍率")
    cached_token_weight: float = Field(1.0, description="缓存命中 token 权重[0,1]")


class CreditPricingResponse(BaseModel):
    """积分定价配置响应"""
    default_token_rate: int = 1000
    model_multipliers: Dict[str, float] = Field(default_factory=dict)
    feature_multipliers: Dict[str, float] = Field(default_factory=dict)
    cached_token_weight: float = 1.0


class AssignSubscriptionRequest(BaseModel):
    """分配/变更订阅请求"""
    plan_key: str = Field(..., min_length=1, description="计划标识")
    current_period_end: Optional[str] = Field(
        None, description="当前周期结束时间(ISO8601,可空)",
    )
