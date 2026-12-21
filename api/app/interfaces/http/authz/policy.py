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

"""接口权限策略表

把"HTTP 方法 + 路径模板"映射到 RBAC 权限码与作用域。策略表只描述
"动作许可"；认证、功能开关、服务层业务不变量与对象 ACL 仍各自独立执行。

约定:
- 路径不含 `/api` 前缀，与 `create_api_routes()` 返回的路由路径一致
- `platform` 作用域不并入组织内授予；`organization` 作用域要求路径/查询
  参数或 `X-Org-Id` 提供目标组织，并校验成员关系
- 管理前缀（`/admin`、`/app-config`）下的路由必须登记策略或显式豁免，
  供"默认拒绝"开关识别未分类路由
"""
from dataclasses import dataclass, replace
from typing import Optional

from app.domain.identity.services.access_resolver import (
    SCOPE_ORGANIZATION,
    SCOPE_PLATFORM,
)

# 管理前缀下仍需登录但不应绑定管理权限码的用户自助路由
ADMIN_PREFIX_EXEMPTIONS: frozenset[tuple[str, str]] = frozenset({
    ("GET", "/app-config/features"),
    ("GET", "/app-config/ui"),
    ("GET", "/app-config/chat-models"),
    ("GET", "/app-config/my-models"),
    ("POST", "/app-config/my-models"),
    ("POST", "/app-config/my-models/test"),
    ("POST", "/app-config/my-models/{model_id}/default"),
    ("POST", "/app-config/my-models/{model_id}/enabled"),
    ("PUT", "/app-config/my-models/{model_id}"),
    ("DELETE", "/app-config/my-models/{model_id}"),
})

_ADMIN_PATH_PREFIXES = ("/admin/", "/app-config/")

# 组织控制台自助路由：无目标组织可解析，登录即可；服务端只返回可管理组织
ORGANIZATION_SELF_SERVICE_ROUTES: frozenset[tuple[str, str]] = frozenset({
    ("GET", "/organization/organizations"),
})


@dataclass(frozen=True)
class PermissionPolicy:
    """单条路由的权限策略

    Attributes:
        code: 所需权限码
        scope: 作用域（platform / organization）
        membership: 组织作用域下是否要求 active 成员关系
        deny_status: 缺少权限时的状态码（默认 403；对外接口可设 404）
        super_admin_only: 是否仅超级管理员可调用（不可委派能力）
        platform_admin_readonly: 平台管理员可只读放行（用于跨组织查看，
            写方法仍按成员关系与权限码拒绝）
        platform_admin_code: 平台管理员只读查看时改为校验的平台权限码
    """

    code: str
    scope: str = SCOPE_PLATFORM
    membership: bool = True
    deny_status: int = 403
    super_admin_only: bool = False
    platform_admin_readonly: bool = False
    platform_admin_code: Optional[str] = None


def _platform(code: str, deny_status: int = 403) -> PermissionPolicy:
    """构造平台作用域策略

    Args:
        code: 权限码
        deny_status: 缺少权限时的状态码
    """
    return PermissionPolicy(code=code, deny_status=deny_status)


def _organization(code: str, deny_status: int = 403) -> PermissionPolicy:
    """构造组织作用域策略

    Args:
        code: 权限码
        deny_status: 缺少权限时的状态码
    """
    return PermissionPolicy(
        code=code,
        scope=SCOPE_ORGANIZATION,
        membership=True,
        deny_status=deny_status,
    )


def _organization_readable(
        code: str,
        deny_status: int = 403,
        platform_admin_code: Optional[str] = None,
) -> PermissionPolicy:
    """构造平台管理员可只读查看的组织作用域策略

    组织 owner/admin 仍按成员关系与权限码判定；平台管理员（role=admin）
    跨组织只读查看时免成员关系与组织权限码；声明 `platform_admin_code`
    时平台管理员仍需持有该平台权限码。写方法不适用本标记。

    Args:
        code: 权限码
        deny_status: 缺少权限时的状态码
        platform_admin_code: 平台管理员只读查看所需平台权限码
    """
    return PermissionPolicy(
        code=code,
        scope=SCOPE_ORGANIZATION,
        membership=True,
        deny_status=deny_status,
        platform_admin_readonly=True,
        platform_admin_code=platform_admin_code,
    )


ROUTE_POLICIES: dict[tuple[str, str], PermissionPolicy] = {
    # ==================== 用户管理 ====================
    ("POST", "/admin/users"): _platform("admin.users.write"),
    ("GET", "/admin/users"): _platform("admin.users.read"),
    ("PUT", "/admin/users/{user_id}/role"): _platform("admin.users.write"),
    ("PUT", "/admin/users/{user_id}/status"): _platform("admin.users.write"),
    ("PUT", "/admin/users/{user_id}/profile"): _platform("admin.users.write"),
    ("PUT", "/admin/users/{user_id}/password"): _platform("admin.users.write"),
    ("GET", "/admin/users/{user_id}/asset-impact"): _platform("admin.users.read"),
    ("DELETE", "/admin/users/{user_id}"): _platform("admin.users.write"),
    ("GET", "/admin/users/{user_id}/sessions"): _platform("admin.users.read"),
    ("GET", "/admin/users/deletion-requests"): _platform("admin.users.read"),
    ("POST", "/admin/users/{user_id}/cancel-deletion"): _platform("admin.users.write"),
    ("GET", "/admin/users/{user_id}/mcp-permissions"): _platform("asset.mcp.read"),
    ("PUT", "/admin/users/{user_id}/mcp-permissions"): _platform("asset.mcp.write"),
    ("GET", "/admin/users/{user_id}/a2a-permissions"): _platform("asset.a2a.read"),
    ("PUT", "/admin/users/{user_id}/a2a-permissions"): _platform("asset.a2a.write"),

    # ==================== MCP / A2A 服务与资产 ====================
    ("GET", "/admin/mcp-servers"): _platform("admin.mcp.read"),
    ("GET", "/admin/mcp-servers/health"): _platform("admin.mcp.read"),
    ("GET", "/admin/mcp-servers/{server_name}/tools"): _platform("admin.mcp.read"),
    ("POST", "/admin/mcp-servers"): _platform("admin.mcp.write"),
    ("PUT", "/admin/mcp-servers/{server_name}"): _platform("admin.mcp.write"),
    ("DELETE", "/admin/mcp-servers/{server_name}"): _platform("admin.mcp.write"),
    ("PUT", "/admin/mcp-servers/{server_name}/enabled"): _platform("admin.mcp.write"),
    ("GET", "/admin/a2a-servers"): _platform("admin.a2a.read"),
    ("POST", "/admin/a2a-servers"): _platform("admin.a2a.write"),
    ("PUT", "/admin/a2a-servers/{a2a_id}"): _platform("admin.a2a.write"),
    ("DELETE", "/admin/a2a-servers/{a2a_id}"): _platform("admin.a2a.write"),
    ("PUT", "/admin/a2a-servers/{a2a_id}/enabled"): _platform("admin.a2a.write"),
    ("GET", "/admin/tool-packs"): _platform("admin.tools.read"),
    ("GET", "/admin/tool-loading"): _platform("admin.tools.read"),
    ("GET", "/admin/user-services/usage"): _platform("admin.server.overview.read"),
    ("POST", "/admin/user-services/mcp-servers/{server_id}/enabled"): _platform("admin.mcp.write"),
    ("POST", "/admin/user-services/a2a-servers/{server_id}/enabled"): _platform("admin.a2a.write"),
    ("POST", "/admin/bots/{bot_id}/transfer"): _platform("admin.bot.write"),
    ("POST", "/admin/user-services/mcp-servers/{server_name}/transfer"): _platform("admin.users.write"),
    ("POST", "/admin/user-services/a2a-servers/{server_id}/transfer"): _platform("admin.users.write"),
    ("GET", "/admin/assets/overview"): _platform("admin.asset.overview.read"),
    ("GET", "/admin/assets/orphans"): _platform("admin.asset.orphans.read"),
    ("POST", "/admin/assets/orphans/skills/archive"): _platform("admin.asset.orphans.write"),
    ("GET", "/bots/shadow-diff"): _platform("admin.bot.read"),

    # ==================== 组织 / 角色 / 权限 / 计划 ====================
    # 组织列表与只读查看路由：平台管理员持 admin.organizations.read 可跨组织查看；写操作仍限超管/组织管理员
    ("GET", "/admin/organizations"): _platform("admin.organizations.read"),
    ("POST", "/admin/organizations"): _platform("admin.users.write"),
    ("DELETE", "/admin/organizations/{org_id}"): _platform("admin.users.write"),
    ("GET", "/admin/organizations/{org_id}"): _organization_readable(
        "org.read", platform_admin_code="admin.organizations.read",
    ),
    ("PUT", "/admin/organizations/{org_id}"): _organization("org.write"),
    ("GET", "/admin/organizations/{org_id}/members"): _organization_readable(
        "org.read", platform_admin_code="admin.organizations.read",
    ),
    ("POST", "/admin/organizations/{org_id}/members"): _organization("org.member.invite"),
    ("DELETE", "/admin/organizations/{org_id}/members/{user_id}"): _organization("org.member.remove"),
    ("GET", "/admin/organizations/{org_id}/users"): _organization_readable(
        "org.user.read", platform_admin_code="admin.organizations.read",
    ),
    ("GET", "/admin/organizations/{org_id}/candidates"): _organization("org.member.invite"),
    ("POST", "/admin/organizations/{org_id}/users"): _organization("org.member.invite"),
    ("PUT", "/admin/organizations/{org_id}/users/{user_id}"): _organization("org.user.write"),
    ("DELETE", "/admin/organizations/{org_id}/users/{user_id}"): _organization("org.member.remove"),
    ("GET", "/admin/organizations/{org_id}/roles"): _organization_readable(
        "org.read", platform_admin_code="admin.organizations.read",
    ),
    ("POST", "/admin/organizations/{org_id}/roles"): _organization("org.role.manage"),
    ("PUT", "/admin/organizations/{org_id}/roles/{role_id}"): _organization("org.role.manage"),
    ("DELETE", "/admin/organizations/{org_id}/roles/{role_id}"): _organization("org.role.manage"),
    ("GET", "/admin/organizations/{org_id}/permissions"): _organization("org.read"),
    ("GET", "/admin/authz-audit"): _platform("admin.audit.read"),

    # ==================== 组织控制台（独立前缀） ====================
    ("GET", "/organization/organizations/{org_id}"): _organization("org.read"),
    ("PUT", "/organization/organizations/{org_id}"): _organization("org.write"),
    ("GET", "/organization/organizations/{org_id}/members"): _organization("org.read"),
    ("POST", "/organization/organizations/{org_id}/members"): _organization("org.member.invite"),
    ("PUT", "/organization/organizations/{org_id}/members/{user_id}"): _organization("org.user.write"),
    ("DELETE", "/organization/organizations/{org_id}/members/{user_id}"): _organization("org.member.remove"),
    ("GET", "/organization/organizations/{org_id}/candidates"): _organization("org.member.invite"),
    ("GET", "/organization/organizations/{org_id}/permissions"): _organization("org.read"),
    ("GET", "/organization/organizations/{org_id}/roles"): _organization("org.read"),
    ("POST", "/organization/organizations/{org_id}/roles"): _organization("org.role.manage"),
    ("PUT", "/organization/organizations/{org_id}/roles/{role_id}"): _organization("org.role.manage"),
    ("DELETE", "/organization/organizations/{org_id}/roles/{role_id}"): _organization("org.role.manage"),
    ("GET", "/organization/organizations/{org_id}/authz-audit"): _organization("org.audit.read"),
    ("GET", "/admin/permissions"): _platform("admin.permissions.read"),
    # 角色管理查看组织角色权限目录：平台作用域，不要求组织成员关系
    ("GET", "/admin/permissions/organization"): _platform("admin.permissions.org.read"),
    ("GET", "/admin/roles"): _platform("admin.roles.read"),
    ("POST", "/admin/roles"): _platform("admin.roles.write"),
    ("PUT", "/admin/roles/{role_id}"): _platform("admin.roles.write"),
    ("DELETE", "/admin/roles/{role_id}"): _platform("admin.roles.write"),
    ("PUT", "/admin/users/{user_id}/roles"): _platform("admin.roles.write"),
    ("GET", "/admin/users/{user_id}/effective-access"): _platform("admin.users.read"),
    ("GET", "/admin/plans"): _platform("billing.plan.manage"),
    ("POST", "/admin/plans"): _platform("billing.plan.manage"),
    ("PUT", "/admin/plans/{plan_key}"): _platform("billing.plan.manage"),
    ("DELETE", "/admin/plans/{plan_key}"): _platform("billing.plan.manage"),
    ("POST", "/admin/plans/{plan_key}/credits"): _platform("billing.plan.manage"),
    ("GET", "/admin/plans/{plan_key}/credits"): _platform("billing.plan.manage"),
    ("POST", "/admin/credits/adjust"): _platform("billing.plan.manage"),
    ("GET", "/admin/credits/pricing"): _platform("billing.plan.manage"),
    ("PUT", "/admin/credits/pricing"): _platform("billing.plan.manage"),
    ("GET", "/admin/credits/usage"): _platform("billing.plan.manage"),
    ("PUT", "/admin/users/{user_id}/subscription"): _platform("billing.plan.manage"),
    ("DELETE", "/admin/users/{user_id}/subscription"): _platform("billing.plan.manage"),
    ("PUT", "/admin/organizations/{org_id}/subscription"): _platform("billing.plan.manage"),

    # ==================== 内容治理 / 系统技能 / 资料库配额 ====================
    ("GET", "/admin/content/memories"): _platform("admin.content.governance.read"),
    ("POST", "/admin/content/memories/{memory_id}/archive"): _platform("admin.content.governance.write"),
    ("GET", "/admin/content/skills"): _platform("admin.content.governance.read"),
    ("POST", "/admin/content/skills/{skill_id}/archive"): _platform("admin.content.governance.write"),
    ("GET", "/admin/skills"): _platform("admin.skill.read"),
    ("GET", "/admin/skills/usage-stats"): _platform("admin.skill.read"),
    ("GET", "/admin/skills/catalog/usage-stats"): _platform("admin.skill.read"),
    ("GET", "/admin/skills/import-report"): _platform("admin.skill.read"),
    ("GET", "/admin/skills/reviews"): _platform("admin.content.review.read"),
    ("POST", "/admin/skills/reviews/{skill_id}/approve"): _platform("admin.content.review.write"),
    ("POST", "/admin/skills/reviews/{skill_id}/reject"): _platform("admin.content.review.write"),
    ("GET", "/admin/skills/{skill_id}/versions"): _platform("admin.skill.read"),
    ("GET", "/admin/skills/{skill_id}/versions/{version_id}"): _platform("admin.skill.read"),
    ("POST", "/admin/skills/{skill_id}/publish"): _platform("admin.skill.write"),
    ("GET", "/admin/skills/{name}/content"): _platform("admin.skill.read"),
    ("POST", "/admin/skills/{name}/content"): _platform("admin.skill.write"),
    ("POST", "/admin/skills/{name}/enable"): _platform("admin.skill.write"),
    ("POST", "/admin/skills/{name}/disable"): _platform("admin.skill.write"),
    # 资料库配额：页面入口由 page.admin.drivequota 控制，接口按读写动作码判定
    ("GET", "/admin/drive/users"): _platform("admin.drive.read"),
    ("GET", "/admin/drive/default-quota"): _platform("admin.drive.read"),
    ("PUT", "/admin/drive/users/{user_id}/quota"): _platform("admin.drive.write"),
    ("POST", "/admin/drive/users/{user_id}/recompute"): _platform("admin.drive.write"),
    ("PUT", "/admin/drive/default-quota"): _platform("admin.drive.write"),

    # ==================== 平台设置 ====================
    ("GET", "/app-config/agent"): _platform("admin.settings.read"),
    ("POST", "/app-config/agent"): _platform("admin.settings.write"),
    ("GET", "/app-config/auth"): _platform("admin.settings.read"),
    ("POST", "/app-config/auth"): _platform("admin.settings.write"),
    ("GET", "/app-config/mcp-servers"): _platform("admin.mcp.read"),
    ("POST", "/app-config/mcp-servers"): _platform("admin.mcp.write"),
    ("POST", "/app-config/mcp-servers/{server_name}/delete"): _platform("admin.mcp.write"),
    ("POST", "/app-config/mcp-servers/{server_name}/enabled"): _platform("admin.mcp.write"),
    ("GET", "/app-config/a2a-servers"): _platform("admin.a2a.read"),
    ("POST", "/app-config/a2a-servers"): _platform("admin.a2a.write"),
    ("POST", "/app-config/a2a-servers/{a2a_id}/delete"): _platform("admin.a2a.write"),
    ("POST", "/app-config/a2a-servers/{a2a_id}/enabled"): _platform("admin.a2a.write"),
    ("GET", "/app-config/models"): _platform("admin.model.read"),
    ("POST", "/app-config/models"): _platform("admin.model.write"),
    ("GET", "/app-config/models/classification"): _platform("admin.model.read"),
    ("PUT", "/app-config/models/classification"): _platform("admin.model.write"),
    ("DELETE", "/app-config/models/classification"): _platform("admin.model.write"),
    ("PUT", "/app-config/models/{model_id}"): _platform("admin.model.write"),
    ("DELETE", "/app-config/models/{model_id}"): _platform("admin.model.write"),
    ("POST", "/app-config/models/{model_id}/enabled"): _platform("admin.model.write"),
    ("POST", "/app-config/models/{model_id}/default"): _platform("admin.model.write"),
    ("POST", "/app-config/models/test"): _platform("admin.model.write"),
    ("POST", "/app-config/models/{model_id}/probe"): _platform("admin.model.write"),
    ("GET", "/app-config/models/usage"): _platform("admin.model.read"),
    ("GET", "/app-config/models/audit"): _platform("admin.model.read"),
    ("GET", "/admin/system-settings"): _platform("admin.settings.read"),
    ("PUT", "/admin/system-settings"): _platform("admin.settings.write"),
    ("GET", "/admin/email-config"): _platform("admin.settings.read"),
    ("PUT", "/admin/email-config"): _platform("admin.settings.write"),
    ("POST", "/admin/email-config/test"): _platform("admin.settings.write"),
    ("GET", "/admin/identity-providers"): _platform("admin.settings.read"),
    ("POST", "/admin/identity-providers"): _platform("admin.settings.write"),
    ("PUT", "/admin/identity-providers/{provider_id}"): _platform("admin.settings.write"),
    ("DELETE", "/admin/identity-providers/{provider_id}"): _platform("admin.settings.write"),
    ("POST", "/admin/identity-providers/{provider_id}/test"): _platform("admin.settings.write"),

    # ==================== 桌面端发布管理 ====================
    ("GET", "/admin/desktop-releases"): _platform("admin.releases.read"),
    ("POST", "/admin/desktop-releases"): _platform("admin.releases.write"),
    ("DELETE", "/admin/desktop-releases/{release_id}"): _platform("admin.releases.write"),
}

# 仅超级管理员可调用的不可委派路由：按路由而非权限码声明，因为同一个码
# （如 `admin.users.write`）既有管理员可用路由，也有超管专属路由
SUPER_ADMIN_ONLY_ROUTES: frozenset[tuple[str, str]] = frozenset({
    ("POST", "/admin/bots/{bot_id}/transfer"),
    ("PUT", "/admin/email-config"),
    ("POST", "/admin/email-config/test"),
    ("GET", "/admin/identity-providers"),
    ("POST", "/admin/identity-providers"),
    ("PUT", "/admin/identity-providers/{provider_id}"),
    ("DELETE", "/admin/identity-providers/{provider_id}"),
    ("POST", "/admin/identity-providers/{provider_id}/test"),
    ("POST", "/admin/organizations"),
    ("DELETE", "/admin/organizations/{org_id}"),
    ("GET", "/admin/system-settings"),
    ("PUT", "/admin/system-settings"),
    ("POST", "/admin/user-services/mcp-servers/{server_name}/transfer"),
    ("POST", "/admin/user-services/a2a-servers/{server_id}/transfer"),
    ("GET", "/admin/users/deletion-requests"),
    ("POST", "/admin/users/{user_id}/cancel-deletion"),
    ("GET", "/admin/users/{user_id}/a2a-permissions"),
    ("PUT", "/admin/users/{user_id}/a2a-permissions"),
    ("PUT", "/admin/users/{user_id}/roles"),
    ("POST", "/app-config/auth"),
})

_unregistered_super_admin_routes = SUPER_ADMIN_ONLY_ROUTES - set(ROUTE_POLICIES)
if _unregistered_super_admin_routes:
    raise RuntimeError(
        f"super-admin-only routes missing policy: {sorted(_unregistered_super_admin_routes)}"
    )

ROUTE_POLICIES = {
    key: replace(policy, super_admin_only=True)
    if key in SUPER_ADMIN_ONLY_ROUTES
    else policy
    for key, policy in ROUTE_POLICIES.items()
}


def resolve_route_path(route: Optional[object]) -> Optional[str]:
    """取路由路径模板并去掉 `/api` 前缀

    Args:
        route: Starlette/FastAPI 路由对象

    Returns:
        归一化路径；无路由或无路径时返回 None
    """
    if route is None:
        return None
    path = getattr(route, "path_format", None) or getattr(route, "path", "")
    if not isinstance(path, str) or not path:
        return None
    return path[4:] if path.startswith("/api/") else path


def is_admin_prefixed_path(path: Optional[str]) -> bool:
    """判断路径是否位于管理前缀下

    Args:
        path: 归一化路径（不含 `/api`）
    """
    return bool(path) and path.startswith(_ADMIN_PATH_PREFIXES)


def is_admin_route_exempt(method: str, path: str) -> bool:
    """判断管理前缀路由是否属于显式豁免

    Args:
        method: HTTP 方法
        path: 归一化路径
    """
    normalized_method = method.upper()
    if (normalized_method, path) in ADMIN_PREFIX_EXEMPTIONS:
        return True
    return normalized_method == "HEAD" and ("GET", path) in ADMIN_PREFIX_EXEMPTIONS


def resolve_policy(method: str, route: Optional[object]) -> Optional[PermissionPolicy]:
    """按请求方法与路由模板查询策略

    Args:
        method: HTTP 方法
        route: Starlette/FastAPI 路由对象

    Returns:
        命中策略；无路由、无路径或未登记时返回 None
    """
    normalized = resolve_route_path(route)
    if normalized is None:
        return None
    normalized_method = method.upper()
    policy = ROUTE_POLICIES.get((normalized_method, normalized))
    if policy is None and normalized_method == "HEAD":
        policy = ROUTE_POLICIES.get(("GET", normalized))
    return policy
