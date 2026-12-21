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

"""套餐计划豁免规则（纯函数）。

超级管理员与平台管理员不受任何套餐计划的额度与有效期约束；
所有套餐校验、额度链与有效权益展示统一调用本模块，避免散落分支。
"""
from typing import Any

PLAN_EXEMPT_ROLES: frozenset[str] = frozenset({"super_admin", "admin"})


def is_plan_exempt_role(role: Any) -> bool:
    """判断平台身份是否豁免套餐约束

    Args:
        role: 平台身份（字符串或 UserRole 枚举，可空）

    Returns:
        属于超级管理员或平台管理员时返回 True
    """
    if role is None:
        return False
    value = getattr(role, "value", role)
    return str(value).strip().lower() in PLAN_EXEMPT_ROLES


def is_plan_exempt_user(user: Any) -> bool:
    """判断用户是否豁免套餐约束

    Args:
        user: 用户领域模型或任意带 role 属性的对象（可空）

    Returns:
        用户平台身份属于豁免角色时返回 True
    """
    if user is None:
        return False
    return is_plan_exempt_role(getattr(user, "role", None))
