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

"""积分额度链解析测试（覆盖 12 条消耗规则真值表）。"""
from datetime import datetime, timedelta

import pytest

from app.domain.subscription.models.credit import (
    CreditGrant,
    CreditGrantStatus,
    CreditSourceType,
)
from app.domain.subscription.services.credit_chain import (
    compute_credits,
    is_grant_active,
    resolve_credit_chain,
    sort_grants_for_consumption,
)


@pytest.mark.parametrize(
    ("has_personal", "has_credits", "has_org", "has_org_plan", "expected"),
    [
        (True, False, False, False, ["personal"]),           # 场景1
        (True, True, False, False, ["personal", "credits"]),  # 场景2
        (False, True, False, False, ["credits"]),             # 场景3
        (False, False, False, False, []),                     # 场景4
        (True, False, True, False, ["personal"]),             # 场景5
        (True, False, True, True, ["organization", "personal"]),  # 场景6
        (True, True, True, False, ["personal", "credits"]),   # 场景7
        (True, True, True, True, ["organization", "personal", "credits"]),  # 场景8
        (False, True, True, False, ["credits"]),              # 场景9
        (False, True, True, True, ["organization", "credits"]),  # 场景10
        (False, False, True, False, []),                      # 场景11
        (False, False, True, True, ["organization"]),         # 场景12
    ],
)
def test_twelve_consumption_rules(
        has_personal, has_credits, has_org, has_org_plan, expected,
):
    """12 条规则全部由同一有序链表达"""
    order = resolve_credit_chain(
        has_personal_plan=has_personal,
        has_credits=has_credits,
        has_org=has_org,
        has_org_plan=has_org_plan,
    )
    assert order == expected


def test_compute_credits_rounds_up():
    """token 换算积分向上取整到两位小数，0 token 返回 0"""
    assert compute_credits(0, 1000) == 0
    assert compute_credits(1, 1000) == 0.01
    assert compute_credits(12400, 1000) == 12.4
    assert compute_credits(2000, 0) == 2


def test_grant_expiry_and_active_flag():
    """过期授予不再视为有效"""
    now = datetime(2026, 12, 18, 12, 0, 0)
    grant = CreditGrant(
        owner_type="user",
        owner_id="u1",
        source=CreditSourceType.SIGNUP_GRANT,
        amount=2000,
        period_end=now - timedelta(days=1),
    )
    assert is_grant_active(grant, now) is False
    permanent = grant.model_copy(update={"period_end": None})
    assert is_grant_active(permanent, now) is True
    exhausted = grant.model_copy(update={"status": CreditGrantStatus.EXPIRED})
    assert is_grant_active(exhausted, now) is False


def test_sort_grants_prefers_earlier_expiry():
    """同段内快过期额度优先消耗，永久额度排最后"""
    g1 = CreditGrant(
        owner_type="user", owner_id="u", source=CreditSourceType.ADMIN_GRANT,
        amount=10, period_end=None,
    )
    g2 = CreditGrant(
        owner_type="user", owner_id="u", source=CreditSourceType.ADMIN_GRANT,
        amount=10, period_end=datetime(2027, 1, 1),
    )
    g3 = CreditGrant(
        owner_type="user", owner_id="u", source=CreditSourceType.ADMIN_GRANT,
        amount=10, period_end=datetime(2026, 12, 20),
    )
    ordered = sort_grants_for_consumption([g1, g2, g3])
    assert [item.id for item in ordered] == [g3.id, g2.id, g1.id]
