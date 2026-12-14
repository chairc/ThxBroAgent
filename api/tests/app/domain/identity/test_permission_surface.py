# -*- coding: utf-8 -*-
"""权限码作用面判定纯函数测试。"""
import pytest

from app.domain.identity.models.permission import (
    is_organization_configurable_code,
    is_platform_privileged_code,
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


def test_organization_configurable_code_excludes_admin_surface():
    """组织可配置码排除平台管理面"""
    assert is_organization_configurable_code("org.read") is True
    assert is_organization_configurable_code("asset.skill.write") is True
    assert is_organization_configurable_code("admin.roles.write") is False
    assert is_organization_configurable_code("page.admin.users") is False
