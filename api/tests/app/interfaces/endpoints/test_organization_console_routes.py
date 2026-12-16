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

"""组织控制台路由与策略覆盖测试。"""
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.application.admin.models import (
    AdminOrgMemberItem,
    AdminOrganizationItem,
    AdminPermissionItem,
    AdminPermissionListResponse,
    AdminRoleItem,
    PaginationMeta,
)
from app.interfaces.http.authz.policy import (
    ORGANIZATION_SELF_SERVICE_ROUTES,
    ROUTE_POLICIES,
)
from app.interfaces.http.organization import router as organization_console
from app.interfaces.http.router import create_api_routes


class _FakeConsoleService:
    """最小组织控制台服务替身"""

    def __init__(self) -> None:
        self.calls: list[tuple] = []

    async def list_manageable(self, operator):
        self.calls.append(("list_manageable", operator.id))
        return [
            AdminOrganizationItem(
                org_id="org-1", slug="design", name="Design",
                owner_user_id=operator.id, status="active", member_count=2,
            ),
        ]

    async def list_members(self, org_id, operator):
        self.calls.append(("list_members", org_id, operator.id))
        return [
            AdminOrgMemberItem(
                user_id="u2", username="alice", platform_role="user",
                member_status="active", role_ids=["role-member"],
                roles=[{"role_id": "role-member", "key": "member", "name": "Member"}],
            ),
        ]

    async def list_permissions(self, org_id, operator):
        self.calls.append(("list_permissions", org_id, operator.id))
        item = AdminPermissionItem(
            code="org.read", resource="org", action="read",
            category="organization", surface="organization",
        )
        return AdminPermissionListResponse(
            permissions=[item], categories={"organization": [item]},
        )

    async def list_roles(self, org_id, operator):
        self.calls.append(("list_roles", org_id, operator.id))
        return [
            AdminRoleItem(
                role_id="role-member", org_id=org_id, key="member",
                name="Member", scope="organization",
            ),
        ]

    async def search_candidates(
        self, org_id, operator, search=None, exact=None, page=1, page_size=20,
    ):
        self.calls.append(("search_candidates", org_id, search, exact))
        return [], PaginationMeta(page=page, page_size=page_size, total=0, total_pages=0)


def _operator() -> SimpleNamespace:
    """构造当前用户替身"""
    return SimpleNamespace(id="u1")


def test_console_flag_off_returns_404(monkeypatch):
    """开关关闭时组织控制台按不存在处理"""
    monkeypatch.delenv("ORGANIZATION_CONSOLE_ENABLED", raising=False)

    with pytest.raises(HTTPException) as error:
        organization_console.require_organization_console_enabled()
    assert error.value.status_code == 404

    monkeypatch.setenv("ORGANIZATION_CONSOLE_ENABLED", "on")
    organization_console.require_organization_console_enabled()


def test_every_organization_route_has_org_policy_or_self_service():
    """组织前缀路由必须登记组织作用域策略，自助列表除外"""
    checked = 0
    for route in create_api_routes().routes:
        path = getattr(route, "path", "")
        if not path.startswith("/organization/"):
            continue
        for method in getattr(route, "methods", set()) or set():
            if method in {"HEAD", "OPTIONS"}:
                continue
            key = (method, path)
            if key in ORGANIZATION_SELF_SERVICE_ROUTES:
                continue
            policy = ROUTE_POLICIES.get(key)
            assert policy is not None, key
            assert policy.scope == "organization", key
            assert policy.code.startswith("org."), key
            checked += 1
    assert checked >= 12


def test_platform_codes_never_appear_in_organization_policies():
    """组织路由不得绑定平台管理码"""
    for key, policy in ROUTE_POLICIES.items():
        if not key[1].startswith("/organization/"):
            continue
        assert not policy.code.startswith("admin."), key
        assert not policy.code.startswith("page.admin."), key


def test_audit_routes_use_dedicated_codes():
    """平台与组织审计查询使用各自作用域的独立码"""
    assert ROUTE_POLICIES[("GET", "/admin/authz-audit")].code == "admin.audit.read"
    org_audit = ROUTE_POLICIES[("GET", "/organization/organizations/{org_id}/authz-audit")]
    assert org_audit.code == "org.audit.read"
    assert org_audit.scope == "organization"


@pytest.mark.asyncio
async def test_list_manageable_returns_only_converted_items():
    """可管理组织列表使用独立响应模型"""
    service = _FakeConsoleService()

    response = await organization_console.list_manageable_organizations(
        service=service, current_user=_operator(),
    )

    assert response.data[0].org_id == "org-1"
    assert service.calls == [("list_manageable", "u1")]


@pytest.mark.asyncio
async def test_member_and_role_responses_are_independent_models():
    """成员 / 角色响应不引用 admin schema，字段语义保持一致"""
    service = _FakeConsoleService()

    members = await organization_console.list_members(
        org_id="org-1", service=service, current_user=_operator(),
    )
    roles = await organization_console.list_roles(
        org_id="org-1", service=service, current_user=_operator(),
    )

    assert members.data.members[0].roles[0].key == "member"
    assert roles.data.roles[0].scope == "organization"


@pytest.mark.asyncio
async def test_permission_response_excludes_platform_codes():
    """组织权限目录响应只包含组织可配置码"""
    service = _FakeConsoleService()

    response = await organization_console.list_permissions(
        org_id="org-1", service=service, current_user=_operator(),
    )

    codes = [item.code for item in response.data.permissions]
    assert codes == ["org.read"]
    assert all(not code.startswith(("admin.", "page.admin.")) for code in codes)


@pytest.mark.asyncio
async def test_candidate_search_forwards_exact_param():
    """候选搜索路由透传用户名或手机号精确查询参数"""
    service = _FakeConsoleService()

    await organization_console.search_candidates(
        org_id="org-1", search=None, exact="13800138000",
        page=1, page_size=20, service=service, current_user=_operator(),
    )

    assert service.calls[-1] == ("search_candidates", "org-1", None, "13800138000")
