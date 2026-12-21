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

"""权限策略表覆盖与查找测试。"""
import ast
import pathlib
from types import SimpleNamespace

from app.interfaces.http.authz import policy as policy_module
from app.interfaces.http.authz.policy import (
    ADMIN_PREFIX_EXEMPTIONS,
    ROUTE_POLICIES,
    SUPER_ADMIN_ONLY_ROUTES,
    is_admin_prefixed_path,
    resolve_policy,
)
from app.interfaces.http.router import create_api_routes

_SKIP_METHODS = {"HEAD", "OPTIONS"}


def _dependency_names(route) -> set[str]:
    """递归收集路由依赖函数名"""
    names: set[str] = set()
    stack = list(getattr(route.dependant, "dependencies", []))
    while stack:
        dependency = stack.pop()
        names.add(getattr(dependency.call, "__name__", ""))
        stack.extend(dependency.dependencies)
    return names


def _http_routes():
    """遍历所有已注册的 HTTP 路由与方法"""
    for route in create_api_routes().routes:
        for method in getattr(route, "methods", set()) or set():
            if method in _SKIP_METHODS:
                continue
            yield route, method


def test_every_policed_route_has_global_enforcement_dependency():
    """策略表覆盖的每条路由都挂载全局校验依赖，没有旁路入口"""
    checked = 0
    for route, method in _http_routes():
        if (method, route.path) not in ROUTE_POLICIES:
            continue
        checked += 1
        assert "enforce_route_permission" in _dependency_names(route), (method, route.path)
    assert checked == len(ROUTE_POLICIES)


def test_legacy_identity_guards_are_removed():
    """旧身份守卫彻底移除：`api/app` 源码零引用，管理端只保留 RBAC 单闸门"""
    app_root = pathlib.Path(policy_module.__file__).resolve().parents[3]
    offenders = []
    for path in app_root.rglob("*.py"):
        source = path.read_text(encoding="utf-8")
        if "require_admin" in source or "require_super_admin" in source:
            offenders.append(str(path.relative_to(app_root)))
    assert offenders == []


def test_policy_table_has_no_orphan_entries():
    """策略表不得登记不存在的路由"""
    registered = {(method, route.path) for route, method in _http_routes()}
    assert not set(ROUTE_POLICIES) - registered


def test_public_routes_are_not_policed():
    """公开路由不进入策略表"""
    public_prefixes = (
        "/auth",
        "/status",
        "/drive/public",
        "/a2a/bots",
        "/automation/webhook",
        "/internal/sandbox",
        "/metrics",
    )
    public_paths = {"/app-config/ui", "/app-config/features"}
    for _method, path in ROUTE_POLICIES:
        assert path not in public_paths
        assert not any(
            path == prefix or path.startswith(prefix + "/")
            for prefix in public_prefixes
        ), path


def test_policy_table_has_no_duplicate_keys():
    """源码中的 dict 键数量与运行时一致，避免重复键静默覆盖"""
    source = pathlib.Path(policy_module.__file__).read_text(encoding="utf-8")
    tree = ast.parse(source)
    assignment = next(
        (
            node for node in tree.body
            if isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.target.id == "ROUTE_POLICIES"
        ),
        None,
    )
    assert isinstance(assignment, ast.AnnAssign)
    assert isinstance(assignment.value, ast.Dict)
    assert len(assignment.value.keys) == len(ROUTE_POLICIES)


def test_resolve_policy_normalizes_api_prefix_and_head():
    """运行时 /api 前缀被剥离，HEAD 回退 GET"""
    route = SimpleNamespace(path_format="/api/admin/users")
    assert resolve_policy("GET", route).code == "admin.users.read"
    assert resolve_policy("HEAD", route).code == "admin.users.read"

    fallback = SimpleNamespace(path="/api/admin/users")
    assert resolve_policy("GET", fallback).code == "admin.users.read"


def test_resolve_policy_returns_none_for_unknown_or_missing_route():
    """未登记与无路由时不返回策略"""
    assert resolve_policy("GET", SimpleNamespace(path_format="/app-config/features")) is None
    assert resolve_policy("GET", None) is None


def test_every_admin_prefixed_route_is_classified():
    """管理前缀下的每条路由都必须有策略或显式豁免"""
    unclassified: list[tuple[str, str]] = []
    for route, method in _http_routes():
        path = route.path
        if not is_admin_prefixed_path(path):
            continue
        if (method, path) in ROUTE_POLICIES:
            continue
        if (method, path) in ADMIN_PREFIX_EXEMPTIONS:
            continue
        unclassified.append((method, path))
    assert unclassified == []


def test_admin_prefix_exemptions_point_to_real_routes():
    """豁免清单不得包含不存在的路由"""
    registered = {(method, route.path) for route, method in _http_routes()}
    assert not set(ADMIN_PREFIX_EXEMPTIONS) - registered


def test_admin_drive_routes_use_dedicated_codes():
    """资料库配额管理不复用业务资料库权限码，且按动作码对平台管理员生效"""
    drive_routes = {
        ("GET", "/admin/drive/users"): "admin.drive.read",
        ("GET", "/admin/drive/default-quota"): "admin.drive.read",
        ("PUT", "/admin/drive/users/{user_id}/quota"): "admin.drive.write",
        ("POST", "/admin/drive/users/{user_id}/recompute"): "admin.drive.write",
        ("PUT", "/admin/drive/default-quota"): "admin.drive.write",
    }
    for key, code in drive_routes.items():
        policy = ROUTE_POLICIES[key]
        assert policy.code == code
        assert policy.super_admin_only is False


def test_role_crud_routes_follow_roles_write_without_super_admin_gate():
    """平台角色 CRUD 按 admin.roles.write 生效；平台角色授予仍为超管专属"""
    for key in (
        ("POST", "/admin/roles"),
        ("PUT", "/admin/roles/{role_id}"),
        ("DELETE", "/admin/roles/{role_id}"),
    ):
        policy = ROUTE_POLICIES[key]
        assert policy.code == "admin.roles.write"
        assert policy.super_admin_only is False
    assert ROUTE_POLICIES[("PUT", "/admin/users/{user_id}/roles")].super_admin_only is True


def test_organization_role_permissions_route_uses_dedicated_platform_code():
    """组织角色权限目录使用独立平台码，供角色管理查看组织角色权限"""
    policy = ROUTE_POLICIES[("GET", "/admin/permissions/organization")]
    assert policy.code == "admin.permissions.org.read"
    assert policy.scope == "platform"
    assert policy.super_admin_only is False


def test_plan_and_subscription_routes_follow_billing_plan_manage():
    """套餐与订阅路由按 billing.plan.manage 判定，不再限超管专属"""
    plan_routes = (
        ("GET", "/admin/plans"),
        ("PUT", "/admin/plans/{plan_key}"),
        ("DELETE", "/admin/plans/{plan_key}"),
        ("PUT", "/admin/users/{user_id}/subscription"),
        ("DELETE", "/admin/users/{user_id}/subscription"),
        ("PUT", "/admin/organizations/{org_id}/subscription"),
    )
    for key in plan_routes:
        policy = ROUTE_POLICIES[key]
        assert policy.code == "billing.plan.manage"
        assert policy.scope == "platform"
        assert policy.super_admin_only is False
        assert key not in SUPER_ADMIN_ONLY_ROUTES


def test_admin_module_routes_use_dedicated_codes():
    """系统管理各模块路由使用专属读写码，MCP/A2A/资产处置不再限超管专属"""
    expected = {
        ("GET", "/admin/organizations"): "admin.organizations.read",
        ("GET", "/admin/content/memories"): "admin.content.governance.read",
        ("POST", "/admin/content/memories/{memory_id}/archive"): "admin.content.governance.write",
        ("GET", "/admin/content/skills"): "admin.content.governance.read",
        ("POST", "/admin/content/skills/{skill_id}/archive"): "admin.content.governance.write",
        ("GET", "/admin/skills"): "admin.skill.read",
        ("POST", "/admin/skills/{skill_id}/publish"): "admin.skill.write",
        ("GET", "/admin/skills/reviews"): "admin.content.review.read",
        ("POST", "/admin/skills/reviews/{skill_id}/approve"): "admin.content.review.write",
        ("POST", "/admin/skills/reviews/{skill_id}/reject"): "admin.content.review.write",
        ("GET", "/admin/mcp-servers"): "admin.mcp.read",
        ("POST", "/admin/mcp-servers"): "admin.mcp.write",
        ("GET", "/admin/a2a-servers"): "admin.a2a.read",
        ("POST", "/admin/a2a-servers"): "admin.a2a.write",
        ("GET", "/admin/tool-packs"): "admin.tools.read",
        ("GET", "/admin/tool-loading"): "admin.tools.read",
        ("GET", "/admin/user-services/usage"): "admin.server.overview.read",
        ("POST", "/admin/user-services/mcp-servers/{server_id}/enabled"): "admin.mcp.write",
        ("POST", "/admin/user-services/a2a-servers/{server_id}/enabled"): "admin.a2a.write",
        ("GET", "/admin/assets/overview"): "admin.asset.overview.read",
        ("GET", "/admin/assets/orphans"): "admin.asset.orphans.read",
        ("POST", "/admin/assets/orphans/skills/archive"): "admin.asset.orphans.write",
        ("GET", "/bots/shadow-diff"): "admin.bot.read",
        ("POST", "/admin/bots/{bot_id}/transfer"): "admin.bot.write",
        ("GET", "/app-config/mcp-servers"): "admin.mcp.read",
        ("GET", "/app-config/a2a-servers"): "admin.a2a.read",
    }
    for key, code in expected.items():
        assert ROUTE_POLICIES[key].code == code
    for key in (
        ("POST", "/admin/mcp-servers"),
        ("PUT", "/admin/mcp-servers/{server_name}"),
        ("DELETE", "/admin/mcp-servers/{server_name}"),
        ("POST", "/admin/a2a-servers"),
        ("PUT", "/admin/a2a-servers/{a2a_id}"),
        ("DELETE", "/admin/a2a-servers/{a2a_id}"),
        ("GET", "/admin/assets/overview"),
        ("GET", "/admin/assets/orphans"),
        ("POST", "/admin/assets/orphans/skills/archive"),
    ):
        assert ROUTE_POLICIES[key].super_admin_only is False
        assert key not in SUPER_ADMIN_ONLY_ROUTES


def test_model_and_desktop_release_routes_use_dedicated_codes():
    """模型供应商与桌面版本管理按独立读写码判定，不再复用 admin.settings.*"""
    expected = {
        ("GET", "/app-config/models"): "admin.model.read",
        ("GET", "/app-config/models/classification"): "admin.model.read",
        ("GET", "/app-config/models/usage"): "admin.model.read",
        ("GET", "/app-config/models/audit"): "admin.model.read",
        ("POST", "/app-config/models"): "admin.model.write",
        ("PUT", "/app-config/models/classification"): "admin.model.write",
        ("DELETE", "/app-config/models/classification"): "admin.model.write",
        ("PUT", "/app-config/models/{model_id}"): "admin.model.write",
        ("DELETE", "/app-config/models/{model_id}"): "admin.model.write",
        ("POST", "/app-config/models/{model_id}/enabled"): "admin.model.write",
        ("POST", "/app-config/models/{model_id}/default"): "admin.model.write",
        ("POST", "/app-config/models/test"): "admin.model.write",
        ("POST", "/app-config/models/{model_id}/probe"): "admin.model.write",
        ("GET", "/admin/desktop-releases"): "admin.releases.read",
        ("POST", "/admin/desktop-releases"): "admin.releases.write",
        ("DELETE", "/admin/desktop-releases/{release_id}"): "admin.releases.write",
    }
    for key, code in expected.items():
        policy = ROUTE_POLICIES[key]
        assert policy.code == code
        assert policy.scope == "platform"
        assert policy.super_admin_only is False
        assert key not in SUPER_ADMIN_ONLY_ROUTES


def test_organization_platform_read_routes_require_org_management_read_code():
    """平台管理员只读组织详情/成员/用户/角色时仍需 admin.organizations.read"""
    for key in (
        ("GET", "/admin/organizations/{org_id}"),
        ("GET", "/admin/organizations/{org_id}/members"),
        ("GET", "/admin/organizations/{org_id}/users"),
        ("GET", "/admin/organizations/{org_id}/roles"),
    ):
        policy = ROUTE_POLICIES[key]
        assert policy.platform_admin_readonly is True
        assert policy.platform_admin_code == "admin.organizations.read"


def test_super_admin_only_flag_is_applied_to_policies():
    """策略对象上的 super_admin_only 与常量集合一致"""
    flagged = {key for key, policy in ROUTE_POLICIES.items() if policy.super_admin_only}
    assert flagged == set(SUPER_ADMIN_ONLY_ROUTES)
