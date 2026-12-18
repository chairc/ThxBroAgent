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

"""积分额度链解析与 token-积分换算（纯函数）。

12 条消耗规则收敛为单一有序链：组织段 → 个人段 → 积分段；
存在性由调用方判定后传入布尔标记，本模块不访问外部资源。
"""
from datetime import datetime
from typing import List, Optional, Sequence

from app.domain.subscription.models.credit import (
    CreditGrant,
    CreditGrantStatus,
    CreditSourceType,
    ceil_credit,
)

SEGMENT_ORG = "organization"
SEGMENT_PERSONAL = "personal"
SEGMENT_CREDITS = "credits"

INTEGRAL_SOURCES = frozenset({
    CreditSourceType.RECHARGE,
    CreditSourceType.ADMIN_GRANT,
    CreditSourceType.SIGNUP_GRANT,
})

DEFAULT_TOKEN_RATE = 1000


def resolve_credit_chain(
        *,
        has_personal_plan: bool,
        has_credits: bool,
        has_org: bool,
        has_org_plan: bool,
) -> List[str]:
    """按 12 条规则解析可用额度链顺序。

    Args:
        has_personal_plan: 是否存在生效个人套餐
        has_credits: 是否存在可用积分
        has_org: 是否属于组织
        has_org_plan: 组织是否存在生效组织套餐

    Returns:
        按消耗优先级排列的段位列表（organization/personal/credits）；
        空列表表示无可用额度（无法对话）
    """
    order: List[str] = []
    if has_org and has_org_plan:
        order.append(SEGMENT_ORG)
    if has_personal_plan:
        order.append(SEGMENT_PERSONAL)
    if has_credits:
        order.append(SEGMENT_CREDITS)
    return order


def is_grant_active(grant: CreditGrant, now: Optional[datetime] = None) -> bool:
    """判断授予记录在给定时刻是否仍有效（含剩余为 0 的有效授予）

    Args:
        grant: 额度授予记录
        now: 当前时间；None 表示不校验有效期
    """
    if grant.status != CreditGrantStatus.ACTIVE:
        return False
    if now is None or grant.period_end is None:
        return True
    return grant.period_end > now


def is_grant_expired(grant: CreditGrant, now: datetime) -> bool:
    """判断授予记录是否已过期（仅对 active 且 period_end 已到者成立）

    Args:
        grant: 额度授予记录
        now: 当前时间
    """
    return (
        grant.status == CreditGrantStatus.ACTIVE
        and grant.period_end is not None
        and grant.period_end <= now
    )


def sort_grants_for_consumption(grants: Sequence[CreditGrant]) -> List[CreditGrant]:
    """按消耗顺序排序：快过期的在前，永久额度（period_end 为空）排最后

    Args:
        grants: 授予记录列表
    """
    return sorted(
        grants,
        key=lambda grant: (
            grant.period_end is None,
            grant.period_end or datetime.max,
            grant.created_at or datetime.min,
        ),
    )


def compute_credits(billable_tokens: int, token_rate: Optional[int]) -> float:
    """将 token 数换算为积分数（向上取整到 2 位小数）。

    Args:
        billable_tokens: 计费 token 数
        token_rate: 每多少 token 记 1 积分（<=0 或缺省回退 1000）

    Returns:
        应扣积分（token 为 0 时返回 0.0，正数最小 0.01）
    """
    tokens = max(0, int(billable_tokens or 0))
    if tokens <= 0:
        return 0.0
    rate = int(token_rate or 0)
    if rate <= 0:
        rate = DEFAULT_TOKEN_RATE
    return ceil_credit(tokens / rate)
