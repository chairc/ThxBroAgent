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

"""有效权益解析（纯函数）。

解析顺序：组织订阅 → 用户订阅 → 默认计划，命中即整包采用；
计划只提供配额与能力上限，不参与权限计算。
"""
from typing import Any, Dict, Optional, Tuple

from app.domain.subscription.models.plan import Plan

SOURCE_ORG = "org"
SOURCE_USER = "user"
SOURCE_DEFAULT = "default"
SOURCE_NONE = "none"


def resolve_effective_plan(
    default_plan: Optional[Plan],
    user_plan: Optional[Plan],
    org_plan: Optional[Plan],
) -> Tuple[Optional[str], str, Dict[str, Any]]:
    """解析生效计划与权益

    Args:
        default_plan: 默认计划（is_default=true）
        user_plan: 用户订阅计划
        org_plan: 组织订阅计划（优先级最高）

    Returns:
        (计划 key, 来源, 权益键值表)；无任何计划时为 (None, "none", {})
    """
    for source, plan in (
        (SOURCE_ORG, org_plan),
        (SOURCE_USER, user_plan),
        (SOURCE_DEFAULT, default_plan),
    ):
        if plan is not None:
            return plan.key, source, dict(plan.entitlements)
    return None, SOURCE_NONE, {}
