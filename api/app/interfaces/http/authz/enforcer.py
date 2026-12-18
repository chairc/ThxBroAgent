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

"""接口 RBAC 鉴权执行依赖

管理端唯一授权闸门：按路由策略校验权限码、组织作用域与超管专属能力。

灰度:
- shadow: 未通过时记录 would-deny 日志后放行（观察期）
- on: 未通过时按策略返回 400/403/404（默认，fail-closed）
"""
import inspect
import logging
from dataclasses import replace
from typing import Optional

from fastapi import HTTPException
from starlette.requests import HTTPConnection, Request

from app.bootstrap.wiring.identity import get_authz_snapshot_service
from app.core.features import (
    PermissionEnforceMode,
    get_permission_enforce_mode,
    is_authz_admin_route_default_deny_enabled,
)
from app.core.i18n import localized
from app.core.metrics.authz import AUTHZ_DENIALS
from app.domain.identity.models.organization import OrganizationMemberStatus
from app.domain.identity.models.user import User, UserRole
from app.domain.identity.services.access_resolver import (
    SCOPE_ORGANIZATION,
    SCOPE_PLATFORM,
)
from app.infrastructure.storage.postgres import get_uow
from app.interfaces.http.authz.policy import (
    PermissionPolicy,
    is_admin_prefixed_path,
    is_admin_route_exempt,
    resolve_policy,
    resolve_route_path,
)
from app.interfaces.http.dependencies import get_current_user

logger = logging.getLogger(__name__)

_DENIED_MESSAGE = "You do not have permission to perform this action"
_ORG_REQUIRED_MESSAGE = "Organization scope is required for this operation"
_UNAVAILABLE_MESSAGE = "The permission service is temporarily unavailable"

# shadow 日志按"用户 + 方法 + 路径 + 权限码"去重，避免同一请求刷屏
_shadow_logged: set[tuple[str, str, str, str]] = set()
_SHADOW_LOG_LIMIT = 2048

# 功能开关守卫：RBAC 在其之前执行，需先让关闭态继续返回 404，避免泄露路由存在性
_FEATURE_GATE_NAMES = {
    "require_subscription_plan_enabled",
    "require_drive_admin_enabled",
    "require_bot_registry_enabled",
    "require_credits_user_subscription_enabled",
    "require_credits_recharge_enabled_optional",
    "require_credits_admin_enabled",
}


def _log_shadow_deny(
        user: User,
        request: Request,
        policy: PermissionPolicy,
        org_id: Optional[str],
        reason: str,
) -> None:
    """记录 shadow 模式下"本应拒绝"的请求

    Args:
        user: 当前用户
        request: 请求对象
        policy: 命中的策略
        org_id: 组织作用域
        reason: 未通过原因
    """
    key = (user.id, request.method, request.url.path, policy.code)
    if key in _shadow_logged:
        return
    if len(_shadow_logged) >= _SHADOW_LOG_LIMIT:
        _shadow_logged.clear()
    _shadow_logged.add(key)
    logger.warning(
        "permission shadow deny: user=%s role=%s org=%s method=%s path=%s required=%s reason=%s",
        user.id,
        user.role.value,
        org_id or "-",
        request.method,
        request.url.path,
        policy.code,
        reason,
    )


def _deny_or_shadow(
        mode: PermissionEnforceMode,
        request: Request,
        policy: PermissionPolicy,
        user: User,
        org_id: Optional[str],
        reason: str,
) -> None:
    """按灰度模式拒绝或记录后放行

    Args:
        mode: 当前灰度模式
        request: 请求对象
        policy: 命中的策略
        user: 当前用户
        org_id: 组织作用域
        reason: 未通过原因
    """
    AUTHZ_DENIALS.labels(mode=mode.value, reason=reason).inc()
    if mode is PermissionEnforceMode.SHADOW:
        _log_shadow_deny(user, request, policy, org_id, reason)
        return
    logger.warning(
        "permission denied: user=%s role=%s org=%s method=%s path=%s required=%s reason=%s",
        user.id,
        user.role.value,
        org_id or "-",
        request.method,
        request.url.path,
        policy.code,
        reason,
    )
    raise HTTPException(
        status_code=policy.deny_status,
        detail=localized(_DENIED_MESSAGE),
    )


def _resolve_org_id(request: Request) -> Optional[str]:
    """解析组织作用域

    优先级: 路径参数 org_id > 查询参数 org_id > 请求头 X-Org-Id

    Args:
        request: 请求对象

    Returns:
        组织 ID；均缺失时返回 None
    """
    path_org = request.path_params.get("org_id")
    if isinstance(path_org, str) and path_org.strip():
        return path_org.strip()
    query_org = request.query_params.get("org_id")
    if query_org and query_org.strip():
        return query_org.strip()
    header_org = request.headers.get("X-Org-Id")
    if header_org and header_org.strip():
        return header_org.strip()
    return None


async def _run_feature_gates(route: object) -> None:
    """先执行功能开关守卫，保留"关闭即 404"的既有语义

    RBAC 作为全局依赖会先于端点级守卫执行；若功能开关关闭，必须让开关
    守卫先返回 404，而不是先被权限码判成 403，泄露路由存在性。

    Args:
        route: 当前路由对象

    Raises:
        HTTPException: 功能开关关闭时由对应守卫抛出 404
    """
    stack = list(getattr(getattr(route, "dependant", None), "dependencies", []))
    while stack:
        dependency = stack.pop()
        call = getattr(dependency, "call", None)
        if getattr(call, "__name__", "") in _FEATURE_GATE_NAMES:
            result = call()
            if inspect.isawaitable(result):
                await result
        stack.extend(getattr(dependency, "dependencies", []))


async def _load_user(request: Request) -> User:
    """加载当前请求的完整用户

    Args:
        request: 请求对象

    Returns:
        当前用户

    Raises:
        HTTPException: 未认证或账户状态失效
    """
    user_id = getattr(request.state, "user_id", None)
    if not user_id:
        raise HTTPException(
            status_code=401,
            detail=localized("Authentication token not provided"),
        )
    return await get_current_user(request, user_id)


async def _enforce_unclassified_admin_route(
        connection: Request, route: object,
) -> None:
    """管理前缀下未登记策略的路由：按开关默认拒绝

    仅当 `AUTHZ_ADMIN_ROUTE_DEFAULT_DENY` 开启时生效；豁免清单内的用户自助
    路由与超级管理员不受影响。关闭时保持"未登记即放行"的现状。

    Args:
        connection: 当前请求
        route: 命中的路由对象

    Raises:
        HTTPException: 未分类管理路由在开启态被拒绝时抛出
    """
    if not is_authz_admin_route_default_deny_enabled():
        return
    path = resolve_route_path(route)
    if not is_admin_prefixed_path(path) or is_admin_route_exempt(connection.method, path):
        return
    mode = get_permission_enforce_mode()

    user = await _load_user(connection)
    if user.role is UserRole.SUPER_ADMIN:
        return
    if mode is PermissionEnforceMode.SHADOW:
        AUTHZ_DENIALS.labels(
            mode=PermissionEnforceMode.SHADOW.value,
            reason="unregistered_admin_route",
        ).inc()
        logger.warning(
            "permission shadow deny: user=%s role=%s method=%s path=%s reason=unregistered_admin_route",
            user.id,
            user.role.value,
            connection.method,
            path,
        )
        return
    AUTHZ_DENIALS.labels(
        mode=PermissionEnforceMode.ON.value,
        reason="unregistered_admin_route",
    ).inc()
    logger.warning(
        "permission denied: user=%s role=%s method=%s path=%s reason=unregistered_admin_route",
        user.id,
        user.role.value,
        connection.method,
        path,
    )
    raise HTTPException(
        status_code=403,
        detail=localized(_DENIED_MESSAGE),
    )


async def enforce_route_permission(connection: HTTPConnection) -> None:
    """按策略表校验当前请求的权限码

    作为全局依赖挂载；无策略与 WebSocket 请求直接放行，
    管理前缀下未登记策略的路由由默认拒绝开关单独处理

    Args:
        connection: HTTP 或 WebSocket 连接

    Raises:
        HTTPException: 未通过策略校验时抛出
    """
    if not isinstance(connection, Request):
        return

    route = connection.scope.get("route")
    policy = resolve_policy(connection.method, route)
    if policy is None:
        await _enforce_unclassified_admin_route(connection, route)
        return

    mode = get_permission_enforce_mode()

    await _run_feature_gates(route)

    user = await _load_user(connection)
    if user.role is UserRole.SUPER_ADMIN:
        return
    if policy.super_admin_only:
        _deny_or_shadow(mode, connection, policy, user, None, "super_admin_only")
        return
    if policy.platform_admin_readonly and user.role is UserRole.ADMIN:
        # 平台管理员跨组织只读查看：未声明平台码时免成员关系与组织权限码；
        # 声明 platform_admin_code 时改为按该平台权限码校验。写方法不走本分支
        if policy.platform_admin_code is None:
            return
        policy = replace(
            policy,
            code=policy.platform_admin_code,
            scope=SCOPE_PLATFORM,
            platform_admin_readonly=False,
        )

    org_id = _resolve_org_id(connection) if policy.scope == SCOPE_ORGANIZATION else None
    if policy.scope == SCOPE_ORGANIZATION and org_id is None:
        if mode is PermissionEnforceMode.SHADOW:
            _log_shadow_deny(user, connection, policy, org_id, "missing_org_scope")
            return
        logger.warning(
            "permission denied: user=%s role=%s org=- method=%s path=%s required=%s reason=missing_org_scope",
            user.id,
            user.role.value,
            connection.method,
            connection.url.path,
            policy.code,
        )
        raise HTTPException(
            status_code=400,
            detail=localized(_ORG_REQUIRED_MESSAGE),
        )

    try:
        async with get_uow() as uow:
            if policy.scope == SCOPE_ORGANIZATION and policy.membership:
                member = await uow.organization.get_member(org_id, user.id)
                if member is None or member.status is not OrganizationMemberStatus.ACTIVE:
                    _deny_or_shadow(
                        mode, connection, policy, user, org_id, "not_member",
                    )
                    return
            codes = await get_authz_snapshot_service().resolve_scoped_codes(
                uow=uow,
                user=user,
                scope=policy.scope,
                org_id=org_id,
            )
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("permission check failed: %s", exc)
        raise HTTPException(
            status_code=503,
            detail=localized(_UNAVAILABLE_MESSAGE),
        ) from exc

    if policy.code in codes:
        return

    _deny_or_shadow(mode, connection, policy, user, org_id, "missing_code")
