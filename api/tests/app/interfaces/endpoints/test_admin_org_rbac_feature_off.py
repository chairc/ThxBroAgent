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

"""订阅计划开关关闭态与权限系统路由注册测试。"""
import pytest
from fastapi import HTTPException

from app.core.features import is_subscription_plan_enabled
from app.interfaces.http.admin.app_config_routes import get_ui_features
from app.interfaces.http.dependencies import require_subscription_plan_enabled
from app.interfaces.http.router import create_api_routes

_SUBSCRIPTION_PATHS = {
    "/admin/plans",
    "/admin/plans/{plan_key}",
    "/admin/users/{user_id}/subscription",
    "/admin/organizations/{org_id}/subscription",
}


def _route_pairs() -> set[tuple[str, str]]:
    """收集全部路由的 (path, method) 组合"""
    pairs: set[tuple[str, str]] = set()
    for route in create_api_routes().routes:
        for method in getattr(route, "methods", set()) or set():
            pairs.add((route.path, method))
    return pairs


def _dependency_names(route) -> set[str]:
    """递归收集路由依赖函数名"""
    names: set[str] = set()
    stack = list(getattr(route.dependant, "dependencies", []))
    while stack:
        dependency = stack.pop()
        names.add(getattr(dependency.call, "__name__", ""))
        stack.extend(dependency.dependencies)
    return names


def test_flag_defaults_on_and_off_override(monkeypatch):
    """订阅计划开关默认开启，可显式关闭"""
    monkeypatch.delenv("SUBSCRIPTION_PLAN_ENABLED", raising=False)
    assert is_subscription_plan_enabled() is True
    monkeypatch.setenv("SUBSCRIPTION_PLAN_ENABLED", "off")
    assert is_subscription_plan_enabled() is False


def test_guard_returns_404_when_off(monkeypatch):
    """关闭时守卫返回 404（接口按不存在处理）"""
    monkeypatch.setenv("SUBSCRIPTION_PLAN_ENABLED", "off")
    with pytest.raises(HTTPException) as plan_error:
        require_subscription_plan_enabled()
    assert plan_error.value.status_code == 404


def test_guard_passes_when_on(monkeypatch):
    """开启时守卫放行"""
    monkeypatch.setenv("SUBSCRIPTION_PLAN_ENABLED", "on")
    assert require_subscription_plan_enabled() is None


def test_new_admin_routes_are_registered():
    """19 个新接口全部注册"""
    pairs = _route_pairs()
    expected = {
        ("/admin/organizations", "GET"),
        ("/admin/organizations", "POST"),
        ("/admin/organizations/{org_id}", "PUT"),
        ("/admin/organizations/{org_id}/members", "GET"),
        ("/admin/organizations/{org_id}/members", "POST"),
        ("/admin/organizations/{org_id}/members/{user_id}", "DELETE"),
        ("/admin/permissions", "GET"),
        ("/admin/roles", "GET"),
        ("/admin/roles", "POST"),
        ("/admin/roles/{role_id}", "PUT"),
        ("/admin/roles/{role_id}", "DELETE"),
        ("/admin/users/{user_id}/roles", "PUT"),
        ("/admin/users/{user_id}/effective-access", "GET"),
        ("/admin/plans", "GET"),
        ("/admin/plans/{plan_key}", "PUT"),
        ("/admin/plans/{plan_key}", "DELETE"),
        ("/admin/users/{user_id}/subscription", "PUT"),
        ("/admin/users/{user_id}/subscription", "DELETE"),
        ("/admin/organizations/{org_id}/subscription", "PUT"),
    }
    assert expected <= pairs
    assert len(expected) == 19


def test_new_routes_carry_feature_guards():
    """订阅计划接口仍挂载开关守卫；组织/权限模块已默认生效"""
    routes = create_api_routes().routes
    checked = 0
    for route in routes:
        path = route.path
        if path in _SUBSCRIPTION_PATHS:
            assert "require_subscription_plan_enabled" in _dependency_names(route), path
            checked += 1
    assert checked == 7


@pytest.mark.asyncio
async def test_ui_features_exposes_new_flags(monkeypatch):
    """功能开关快照暴露订阅计划字段，默认 true，显式关闭后为 false"""
    monkeypatch.delenv("SUBSCRIPTION_PLAN_ENABLED", raising=False)
    response = await get_ui_features(_user=object())
    assert response.data["subscription_plan"] is True

    monkeypatch.setenv("SUBSCRIPTION_PLAN_ENABLED", "off")
    response = await get_ui_features(_user=object())
    assert response.data["subscription_plan"] is False


@pytest.mark.asyncio
async def test_ui_features_exposes_permission_enforce_mode(monkeypatch):
    """接口 RBAC 鉴权模式默认 on，并按开关返回枚举值"""
    monkeypatch.delenv("PERMISSION_ENFORCE_MODE", raising=False)
    response = await get_ui_features(_user=object())
    assert response.data["permission_enforce"] == "on"

    monkeypatch.setenv("PERMISSION_ENFORCE_MODE", "shadow")
    response = await get_ui_features(_user=object())
    assert response.data["permission_enforce"] == "shadow"
