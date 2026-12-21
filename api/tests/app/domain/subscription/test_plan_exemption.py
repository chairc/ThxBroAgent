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

"""套餐豁免规则纯函数测试。"""
from types import SimpleNamespace

from app.domain.identity.models.user import User, UserRole
from app.domain.subscription.services.plan_exemption import (
    PLAN_EXEMPT_ROLES,
    is_plan_exempt_role,
    is_plan_exempt_user,
)


def test_exempt_roles_cover_super_admin_and_platform_admin():
    """豁免角色仅包含超级管理员与平台管理员"""
    assert PLAN_EXEMPT_ROLES == frozenset({"super_admin", "admin"})
    assert is_plan_exempt_role("super_admin") is True
    assert is_plan_exempt_role("admin") is True
    assert is_plan_exempt_role(UserRole.SUPER_ADMIN) is True
    assert is_plan_exempt_role(UserRole.ADMIN) is True


def test_non_privileged_roles_are_not_exempt():
    """普通用户与空值不豁免"""
    assert is_plan_exempt_role("user") is False
    assert is_plan_exempt_role(UserRole.USER) is False
    assert is_plan_exempt_role(None) is False
    assert is_plan_exempt_role("") is False


def test_is_plan_exempt_user_reads_role_attribute():
    """用户对象按 role 属性判定，None 安全"""
    assert is_plan_exempt_user(User(id="s1", username="root", role=UserRole.SUPER_ADMIN)) is True
    assert is_plan_exempt_user(User(id="a1", username="ops", role=UserRole.ADMIN)) is True
    assert is_plan_exempt_user(User(id="u1", username="alice", role=UserRole.USER)) is False
    assert is_plan_exempt_user(SimpleNamespace(role="admin")) is True
    assert is_plan_exempt_user(None) is False
