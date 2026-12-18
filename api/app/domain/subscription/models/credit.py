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

"""积分额度领域模型。

额度分为套餐周期额度（plan_cycle）与积分（recharge / admin_grant / signup_grant）；
组织周期额度由组织成员共享，积分仅归属本人。
"""
import math
import uuid
from datetime import datetime
from enum import Enum
from typing import Any, List, Optional

from pydantic import BaseModel, Field

CREDIT_DECIMALS = 2


def normalize_credit(value: Any) -> float:
    """把积分数规范到 2 位小数

    Args:
        value: 原始数值

    Returns:
        规范化后的浮点积分（无法解析时为 0.0）
    """
    try:
        number = float(value or 0)
    except (TypeError, ValueError):
        return 0.0
    if not math.isfinite(number):
        return 0.0
    return round(number, CREDIT_DECIMALS)


def ceil_credit(value: Any) -> float:
    """把积分数向上取整到 2 位小数（正数最小 0.01）

    Args:
        value: 原始数值

    Returns:
        向上取整后的积分（<=0 时返回 0.0）
    """
    try:
        number = float(value or 0)
    except (TypeError, ValueError):
        return 0.0
    if not math.isfinite(number) or number <= 0:
        return 0.0
    scaled = 10 ** CREDIT_DECIMALS
    return math.ceil(number * scaled - 1e-9) / scaled


class CreditSourceType(str, Enum):
    """额度来源类型"""

    PLAN_CYCLE = "plan_cycle"
    RECHARGE = "recharge"
    ADMIN_GRANT = "admin_grant"
    SIGNUP_GRANT = "signup_grant"


class CreditDirection(str, Enum):
    """额度流水方向"""

    GRANT = "grant"
    CONSUME = "consume"
    EXPIRE = "expire"
    ADJUST = "adjust"


class CreditGrantStatus(str, Enum):
    """额度授予状态"""

    ACTIVE = "active"
    EXPIRED = "expired"
    EXHAUSTED = "exhausted"


class CreditGrant(BaseModel):
    """额度授予记录（周期额度桶或永久积分批次）"""

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    owner_type: str
    owner_id: str
    source: CreditSourceType
    plan_key: Optional[str] = None
    source_ref: Optional[str] = None
    amount: float = 0.0
    consumed: float = 0.0
    period_start: Optional[datetime] = None
    period_end: Optional[datetime] = None
    status: CreditGrantStatus = CreditGrantStatus.ACTIVE
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    model_config = {"from_attributes": True}

    @property
    def remaining(self) -> float:
        """剩余可用额度

        Returns:
            剩余额度（不小于 0，保留两位小数）
        """
        return normalize_credit(max(0.0, normalize_credit(self.amount) - normalize_credit(self.consumed)))


class CreditLedgerEntry(BaseModel):
    """额度流水记录"""

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    owner_type: str
    owner_id: str
    grant_id: Optional[str] = None
    plan_key: Optional[str] = None
    direction: CreditDirection
    amount: float = 0.0
    reason: str = ""
    ref_type: Optional[str] = None
    ref_id: Optional[str] = None
    balance_after: Optional[float] = None
    created_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class TurnBillingDetail(BaseModel):
    """单轮扣费的分段明细（哪一段、哪一笔授予扣了多少积分与 token）"""

    segment: str
    owner_type: str
    owner_id: str
    grant_id: str
    plan_key: Optional[str] = None
    token_rate: int = 1000
    tokens: float = 0.0
    credits: float = 0.0


class TurnUsageRecord(BaseModel):
    """单轮对话 token 统计与扣费明细"""

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    org_id: Optional[str] = None
    session_id: Optional[str] = None
    model_id: Optional[str] = None
    model_name: str = ""
    feature: str = "chat"
    request_count: int = 1
    prompt_tokens: int = 0
    cached_tokens: int = 0
    completion_tokens: int = 0
    billable_tokens: float = 0.0
    credit_multiplier: float = 1.0
    credits_consumed: float = 0.0
    overflow_tokens: float = 0.0
    billing_detail: List[TurnBillingDetail] = Field(default_factory=list)
    created_at: Optional[datetime] = None

    model_config = {"from_attributes": True}

    @property
    def total_tokens(self) -> int:
        """输入与输出 token 之和"""
        return self.prompt_tokens + self.completion_tokens


class TurnUsageSummary(BaseModel):
    """用户 / 组织维度的 token 与积分消耗汇总"""

    turn_count: int = 0
    prompt_tokens: int = 0
    cached_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    credits_consumed: float = 0.0
