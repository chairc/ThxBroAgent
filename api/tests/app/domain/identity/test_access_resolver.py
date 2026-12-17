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

"""有效权限解析纯函数测试。"""
from app.domain.identity.models.role import Role, UserRoleAssignment
from app.domain.identity.services.access_resolver import (
    SCOPE_ORGANIZATION,
    SCOPE_PLATFORM,
    resolve_effective_permission_codes,
    resolve_scoped_permission_codes,
)


def _assignment(codes, org_id=None, key="member") -> UserRoleAssignment:
    """构造一条角色授予

    Args:
        codes: 角色权限码
        org_id: 组织 ID
        key: 角色标识
    """
    return UserRoleAssignment(
        role=Role(key=key, name=key, permission_codes=list(codes)),
        org_id=org_id,
    )


def test_union_is_deduplicated_and_sorted():
    """多个角色的权限码并集去重并排序"""
    codes = resolve_effective_permission_codes(
        "user",
        [
            _assignment(["library.write", "org.read"]),
            _assignment(["org.read", "asset.bot.read"], org_id="org-1", key="viewer"),
        ],
    )
    assert codes == ["asset.bot.read", "library.write", "org.read"]


def test_super_admin_gets_all_codes():
    """超级管理员拥有全量权限码"""
    codes = resolve_effective_permission_codes(
        "super_admin",
        [],
        ["org.read", "admin.users.write", "library.read"],
    )
    assert codes == ["admin.users.write", "library.read", "org.read"]


def test_super_admin_without_catalog_falls_back_to_union():
    """未提供全量目录时按角色并集返回，避免伪造成全量"""
    codes = resolve_effective_permission_codes(
        "super_admin",
        [_assignment(["org.read"])],
        None,
    )
    assert codes == ["org.read"]


def test_empty_assignments_return_empty_list():
    """无授予时返回空列表"""
    assert resolve_effective_permission_codes("user", []) == []


def test_regular_user_never_keeps_platform_privileged_codes():
    """普通用户即使被误授予平台管理码也不生效"""
    codes = resolve_effective_permission_codes(
        "user",
        [
            _assignment(["admin.users.write", "page.admin.users", "org.read"]),
        ],
    )
    assert codes == ["org.read"]


def test_platform_admin_keeps_granted_page_codes():
    """平台管理员保留超管授予的页面码"""
    codes = resolve_scoped_permission_codes(
        "admin",
        [],
        [_assignment(["page.admin.roles", "admin.roles.read"])],
        scope=SCOPE_PLATFORM,
    )
    assert codes == ["admin.roles.read", "page.admin.roles"]


def test_organization_scope_strips_platform_codes_for_regular_user():
    """组织作用域下普通用户不并入平台管理码"""
    codes = resolve_scoped_permission_codes(
        "user",
        [],
        [_assignment(["admin.roles.read", "org.role.manage"], org_id="org-1", key="owner")],
        org_id="org-1",
        scope=SCOPE_ORGANIZATION,
    )
    assert codes == ["org.role.manage"]


def test_scoped_platform_includes_platform_role_and_platform_grants():
    """平台作用域并入平台角色码与平台级授予"""
    codes = resolve_scoped_permission_codes(
        "admin",
        ["admin.users.read"],
        [
            _assignment(["asset.mcp.read"], org_id=None, key="member"),
            _assignment(["org.member.remove"], org_id="org-1", key="owner"),
        ],
        scope=SCOPE_PLATFORM,
    )
    assert codes == ["admin.users.read", "asset.mcp.read"]


def test_scoped_platform_ignores_org_assignments():
    """平台作用域不得被组织内角色放大"""
    codes = resolve_scoped_permission_codes(
        "user",
        [],
        [_assignment(["org.member.remove"], org_id="org-1", key="owner")],
        scope=SCOPE_PLATFORM,
    )
    assert codes == []


def test_scoped_organization_includes_target_org_only():
    """组织作用域并入平台级授予与目标组织授予，忽略其他组织"""
    codes = resolve_scoped_permission_codes(
        "user",
        [],
        [
            _assignment(["org.read"], org_id=None, key="viewer"),
            _assignment(["org.role.manage"], org_id="org-1", key="admin"),
            _assignment(["billing.plan.manage"], org_id="org-2", key="owner"),
        ],
        org_id="org-1",
        scope=SCOPE_ORGANIZATION,
    )
    assert codes == ["org.read", "org.role.manage"]


def test_scoped_organization_asset_codes_require_org_grant_and_platform_ceiling():
    """组织作用域 asset 码 = 目标组织授予 ∩ 平台内置 user 角色已勾选码"""
    codes = resolve_scoped_permission_codes(
        "user",
        ["asset.task.write", "asset.task.read", "org.read"],
        [
            _assignment(
                ["asset.mcp.read", "org.member.invite"], org_id=None, key="member",
            ),
            _assignment(
                ["asset.task.read", "asset.library.drive.read", "org.role.manage"],
                org_id="org-1",
                key="member",
            ),
            _assignment(["asset.task.write"], org_id="org-2", key="owner"),
        ],
        org_id="org-1",
        scope=SCOPE_ORGANIZATION,
        platform_user_codes=[
            "asset.task.read",
            "asset.task.write",
            "asset.mcp.read",
            "org.read",
        ],
    )
    assert codes == [
        "asset.task.read",
        "org.member.invite",
        "org.read",
        "org.role.manage",
    ]


def test_scoped_organization_ignores_platform_asset_codes_without_org_grant():
    """组织作用域下平台已勾选 asset 码不直接生效，必须由组织角色授予"""
    codes = resolve_scoped_permission_codes(
        "user",
        ["asset.task.read", "asset.task.write"],
        [
            _assignment(["asset.task.write"], org_id=None, key="member"),
            _assignment(["org.read"], org_id="org-1", key="member"),
        ],
        org_id="org-1",
        scope=SCOPE_ORGANIZATION,
        platform_user_codes=["asset.task.read", "asset.task.write"],
    )
    assert codes == ["org.read"]


def test_scoped_organization_excludes_asset_codes_disabled_at_platform():
    """平台内置 user 角色未勾选的 asset 码即使组织角色曾勾选也不生效"""
    codes = resolve_scoped_permission_codes(
        "user",
        ["asset.task.read"],
        [
            _assignment(
                ["asset.task.read", "asset.automation.write", "org.read"],
                org_id="org-1",
                key="member",
            ),
        ],
        org_id="org-1",
        scope=SCOPE_ORGANIZATION,
        platform_user_codes=["asset.task.read"],
    )
    assert codes == ["asset.task.read", "org.read"]


def test_scoped_organization_without_platform_user_codes_has_no_asset_codes():
    """未传入平台内置 user 角色权限码时组织作用域不产生 asset 码"""
    codes = resolve_scoped_permission_codes(
        "user",
        ["asset.task.read"],
        [
            _assignment(
                ["asset.task.read", "org.read"], org_id="org-1", key="member",
            ),
        ],
        org_id="org-1",
        scope=SCOPE_ORGANIZATION,
    )
    assert codes == ["org.read"]


def test_scoped_platform_keeps_platform_asset_codes_and_ignores_org_asset_codes():
    """平台作用域保留平台侧 asset 码，不并入组织内 asset 授予"""
    codes = resolve_scoped_permission_codes(
        "user",
        ["asset.task.read"],
        [
            _assignment(["asset.task.write"], org_id=None, key="member"),
            _assignment(["asset.automation.write"], org_id="org-1", key="owner"),
        ],
        scope=SCOPE_PLATFORM,
    )
    assert codes == ["asset.task.read", "asset.task.write"]


def test_scoped_super_admin_gets_all_codes():
    """超级管理员按全量目录返回"""
    codes = resolve_scoped_permission_codes(
        "super_admin",
        [],
        [],
        all_permission_codes=["org.read", "admin.users.write"],
    )
    assert codes == ["admin.users.write", "org.read"]
