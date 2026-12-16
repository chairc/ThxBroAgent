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

"""权限码作用面判定纯函数测试。"""
import pytest

from app.domain.identity.models.permission import (
    is_organization_configurable_code,
    is_platform_privileged_code,
    is_platform_role_configurable_code,
    resolve_permission_surface,
)


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("admin.users.write", "admin"),
        ("admin.audit.read", "admin"),
        ("page.admin.users", "admin"),
        ("org.read", "organization"),
        ("org.role.manage", "organization"),
        ("page.organization.members", "organization"),
        ("library.read", "business"),
        ("asset.bot.read", "business"),
        ("billing.plan.manage", "business"),
    ],
)
def test_resolve_permission_surface(code, expected):
    """按前缀解析作用面"""
    assert resolve_permission_surface(code) == expected


def test_platform_privileged_code_only_matches_admin_surface():
    """平台管理面判定只覆盖 admin.* 与 page.admin.*"""
    assert is_platform_privileged_code("admin.users.read") is True
    assert is_platform_privileged_code("page.admin.config") is True
    assert is_platform_privileged_code("page.organization.roles") is False
    assert is_platform_privileged_code("org.read") is False
    assert is_platform_privileged_code("library.write") is False


def test_organization_configurable_code_only_matches_org_scope_and_assets():
    """组织角色可配置码仅含 org.* / page.organization.* / asset.*"""
    assert is_organization_configurable_code("org.read") is True
    assert is_organization_configurable_code("page.organization.members") is True
    assert is_organization_configurable_code("asset.skill.write") is True
    assert is_organization_configurable_code("admin.roles.write") is False
    assert is_organization_configurable_code("page.admin.users") is False
    assert is_organization_configurable_code("admin.permissions.org.read") is False
    assert is_organization_configurable_code("billing.plan.manage") is False
    assert is_organization_configurable_code("library.read") is False


def test_platform_role_configurable_code_only_matches_admin_scope_and_assets():
    """平台角色可配置码含 admin.* / page.admin.* / asset.* 与 billing.plan.manage"""
    assert is_platform_role_configurable_code("admin.users.write") is True
    assert is_platform_role_configurable_code("admin.permissions.org.read") is True
    assert is_platform_role_configurable_code("page.admin.config") is True
    assert is_platform_role_configurable_code("asset.mcp.read") is True
    assert is_platform_role_configurable_code("billing.plan.manage") is True
    assert is_platform_role_configurable_code("org.read") is False
    assert is_platform_role_configurable_code("page.organization.overview") is False
    assert is_platform_role_configurable_code("library.read") is False


def test_module_permission_codes_are_platform_scoped():
    """系统管理模块专用码属平台作用面且仅平台角色可配置"""
    for code in (
        "admin.organizations.read",
        "admin.skill.read",
        "admin.skill.write",
        "admin.bot.read",
        "admin.bot.write",
        "admin.mcp.read",
        "admin.mcp.write",
        "admin.a2a.read",
        "admin.a2a.write",
        "admin.server.overview.read",
        "admin.tools.read",
        "admin.content.governance.read",
        "admin.content.governance.write",
        "admin.content.review.read",
        "admin.content.review.write",
        "admin.asset.overview.read",
        "admin.asset.orphans.read",
        "admin.asset.orphans.write",
        "admin.model.read",
        "admin.model.write",
        "admin.releases.read",
        "admin.releases.write",
    ):
        assert resolve_permission_surface(code) == "admin"
        assert is_platform_role_configurable_code(code) is True
        assert is_organization_configurable_code(code) is False
