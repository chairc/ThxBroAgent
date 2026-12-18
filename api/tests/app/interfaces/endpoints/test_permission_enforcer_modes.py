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

"""接口 RBAC 鉴权执行依赖测试。"""
import logging
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from prometheus_client import REGISTRY
from starlette.requests import Request

from app.core.features import PermissionEnforceMode
from app.domain.identity.models.organization import (
    OrganizationMember,
    OrganizationMemberStatus,
)
from app.domain.identity.models.role import Role, UserRoleAssignment
from app.domain.identity.models.user import User, UserRole
from app.interfaces.http.authz import enforcer
from app.interfaces.http.authz.policy import PermissionPolicy
from app.interfaces.http.router import create_api_routes


@pytest.fixture(autouse=True)
def _reset_shadow_logs():
    """每个用例重置 shadow 去重集合"""
    enforcer._shadow_logged.clear()
    yield
    enforcer._shadow_logged.clear()


def _request(
        path: str = "/api/admin/users",
        method: str = "GET",
        path_params: dict | None = None,
        query: str = "",
        headers: dict | None = None,
) -> Request:
    """构造最小可用 HTTP 请求

    Args:
        path: 请求路径
        method: HTTP 方法
        path_params: 路径参数
        query: 查询串
        headers: 请求头
    """
    raw_headers = [
        (key.lower().encode(), value.encode())
        for key, value in (headers or {}).items()
    ]
    scope = {
        "type": "http",
        "http_version": "1.1",
        "method": method,
        "path": path,
        "raw_path": path.encode(),
        "root_path": "",
        "scheme": "http",
        "query_string": query.encode(),
        "headers": raw_headers,
        "client": ("test", 50000),
        "server": ("test", 80),
        "path_params": path_params or {},
        "route": SimpleNamespace(path_format=path.removeprefix("/api")),
    }
    request = Request(scope)
    request.state.user_id = "u1"
    return request


def _user(role: UserRole = UserRole.ADMIN, user_id: str = "u1") -> User:
    """构造用户"""
    return User(id=user_id, username="tester", role=role)


def _assignment(codes: list[str], org_id: str | None = None, key: str = "member") -> UserRoleAssignment:
    """构造角色授予"""
    return UserRoleAssignment(
        role=Role(key=key, name=key, permission_codes=list(codes)),
        org_id=org_id,
    )


def _platform_role(codes: list[str], role: UserRole = UserRole.ADMIN) -> Role:
    """构造平台角色记录"""
    return Role(key=role.value, name=role.value, scope="platform", permission_codes=list(codes))


class _FakeUoW:
    """最小 UoW 替身"""

    def __init__(
            self,
            assignments: list[UserRoleAssignment] | None = None,
            platform_roles: list[Role] | None = None,
            member: OrganizationMember | None = None,
            fail: bool = False,
    ) -> None:
        self._assignments = assignments or []
        self._platform_roles = platform_roles or []
        self._member = member
        self._fail = fail
        self.access_control = SimpleNamespace(
            list_user_assignments=self._list_assignments,
            list_platform_roles=self._list_platform_roles,
        )
        self.organization = SimpleNamespace(get_member=self._get_member)

    async def _list_assignments(self, _user_id: str):
        return self._assignments

    async def _list_platform_roles(self):
        return self._platform_roles

    async def _get_member(self, _org_id: str, _user_id: str):
        return self._member

    async def __aenter__(self):
        if self._fail:
            raise RuntimeError("db down")
        return self

    async def __aexit__(self, *_args):
        return False


def _patch(
        monkeypatch,
        *,
        mode: PermissionEnforceMode,
        user: User,
        uow: _FakeUoW | None = None,
) -> None:
    """统一替换模式、用户与 UoW

    Args:
        monkeypatch: pytest monkeypatch
        mode: 灰度模式
        user: 当前用户
        uow: UoW 替身
    """
    monkeypatch.setattr(enforcer, "get_permission_enforce_mode", lambda: mode)
    monkeypatch.setattr(enforcer, "_load_user", _async_return(user))
    if uow is not None:
        monkeypatch.setattr(enforcer, "get_uow", lambda: uow)


def _async_return(value):
    """构造返回固定值的异步函数"""
    async def _inner(*_args, **_kwargs):
        return value
    return _inner


@pytest.mark.asyncio
async def test_denials_are_counted_by_mode_and_reason(monkeypatch):
    """on / shadow 拒绝均按模式与原因计数"""
    def count(reason: str, mode: str) -> float:
        return REGISTRY.get_sample_value(
            "authz_denials_total", {"mode": mode, "reason": reason},
        ) or 0.0

    _patch(
        monkeypatch,
        mode=PermissionEnforceMode.ON,
        user=_user(),
        uow=_FakeUoW(platform_roles=[_platform_role(["asset.mcp.read"])]),
    )
    on_before = count("missing_code", "on")
    with pytest.raises(HTTPException):
        await enforcer.enforce_route_permission(_request())
    assert count("missing_code", "on") - on_before == 1

    _patch(
        monkeypatch,
        mode=PermissionEnforceMode.SHADOW,
        user=_user(),
        uow=_FakeUoW(platform_roles=[_platform_role(["asset.mcp.read"])]),
    )
    shadow_before = count("missing_code", "shadow")
    await enforcer.enforce_route_permission(_request())
    assert count("missing_code", "shadow") - shadow_before == 1


@pytest.mark.asyncio
async def test_route_without_policy_is_ignored(monkeypatch):
    """未登记策略的路由直接放行"""
    monkeypatch.setattr(enforcer, "get_permission_enforce_mode", lambda: PermissionEnforceMode.ON)

    async def _boom(*_args, **_kwargs):
        raise AssertionError("should not be called")

    monkeypatch.setattr(enforcer, "_load_user", _boom)

    await enforcer.enforce_route_permission(_request(path="/api/app-config/features"))


@pytest.mark.asyncio
async def test_super_admin_bypasses_permission_checks(monkeypatch):
    """超级管理员直接放行，不查授予表"""
    monkeypatch.setattr(enforcer, "get_permission_enforce_mode", lambda: PermissionEnforceMode.ON)
    monkeypatch.setattr(enforcer, "_load_user", _async_return(_user(UserRole.SUPER_ADMIN)))
    monkeypatch.setattr(
        enforcer,
        "get_uow",
        lambda: (_ for _ in ()).throw(AssertionError("should not query")),
    )

    await enforcer.enforce_route_permission(_request())


@pytest.mark.asyncio
async def test_allowed_code_passes(monkeypatch):
    """平台角色拥有所需权限码时放行"""
    _patch(
        monkeypatch,
        mode=PermissionEnforceMode.ON,
        user=_user(),
        uow=_FakeUoW(platform_roles=[_platform_role(["admin.users.read"])]),
    )

    await enforcer.enforce_route_permission(_request())


@pytest.mark.asyncio
async def test_on_mode_denies_missing_code(monkeypatch):
    """开启态缺少权限码返回 403"""
    _patch(
        monkeypatch,
        mode=PermissionEnforceMode.ON,
        user=_user(),
        uow=_FakeUoW(platform_roles=[_platform_role(["asset.mcp.read"])]),
    )

    with pytest.raises(HTTPException) as error:
        await enforcer.enforce_route_permission(_request())
    assert error.value.status_code == 403


@pytest.mark.asyncio
async def test_shadow_mode_logs_and_allows(monkeypatch, caplog):
    """影子模式记录 would-deny 但不拒绝"""
    caplog.set_level(logging.WARNING, logger=enforcer.__name__)
    _patch(
        monkeypatch,
        mode=PermissionEnforceMode.SHADOW,
        user=_user(),
        uow=_FakeUoW(platform_roles=[_platform_role(["asset.mcp.read"])]),
    )

    await enforcer.enforce_route_permission(_request())
    assert "permission shadow deny" in caplog.text
    assert "required=admin.users.read" in caplog.text


@pytest.mark.asyncio
async def test_org_scope_is_required(monkeypatch):
    """组织策略缺少组织作用域返回 400"""
    _patch(
        monkeypatch,
        mode=PermissionEnforceMode.ON,
        user=_user(UserRole.USER),
        uow=_FakeUoW(),
    )

    with pytest.raises(HTTPException) as error:
        await enforcer.enforce_route_permission(
            _request(path="/api/admin/organizations/{org_id}/members"),
        )
    assert error.value.status_code == 400


@pytest.mark.asyncio
async def test_org_scope_from_header_and_membership(monkeypatch):
    """请求头可提供组织作用域，并通过成员校验"""
    _patch(
        monkeypatch,
        mode=PermissionEnforceMode.ON,
        user=_user(UserRole.USER),
        uow=_FakeUoW(
            member=OrganizationMember(
                org_id="org-1",
                user_id="u1",
                status=OrganizationMemberStatus.ACTIVE,
            ),
            assignments=[_assignment(["org.read"], org_id="org-1", key="viewer")],
            platform_roles=[_platform_role([], UserRole.USER)],
        ),
    )

    await enforcer.enforce_route_permission(
        _request(
            path="/api/admin/organizations/{org_id}/members",
            headers={"X-Org-Id": "org-1"},
        ),
    )


@pytest.mark.asyncio
async def test_org_scope_ignores_other_org_grants(monkeypatch):
    """目标组织之外的授予不参与计算"""
    _patch(
        monkeypatch,
        mode=PermissionEnforceMode.ON,
        user=_user(UserRole.USER),
        uow=_FakeUoW(
            member=OrganizationMember(
                org_id="org-1",
                user_id="u1",
                status=OrganizationMemberStatus.ACTIVE,
            ),
            assignments=[_assignment(["org.read"], org_id="org-2", key="viewer")],
            platform_roles=[_platform_role([], UserRole.USER)],
        ),
    )

    with pytest.raises(HTTPException) as error:
        await enforcer.enforce_route_permission(
            _request(
                path="/api/admin/organizations/{org_id}/members",
                headers={"X-Org-Id": "org-1"},
            ),
        )
    assert error.value.status_code == 403


@pytest.mark.asyncio
async def test_non_member_is_denied(monkeypatch):
    """非组织成员即使有码也拒绝"""
    _patch(
        monkeypatch,
        mode=PermissionEnforceMode.ON,
        user=_user(UserRole.USER),
        uow=_FakeUoW(
            assignments=[_assignment(["org.read"], org_id="org-1", key="viewer")],
            platform_roles=[_platform_role([], UserRole.USER)],
        ),
    )

    with pytest.raises(HTTPException) as error:
        await enforcer.enforce_route_permission(
            _request(
                path="/api/admin/organizations/{org_id}/members",
                headers={"X-Org-Id": "org-1"},
            ),
        )
    assert error.value.status_code == 403


@pytest.mark.asyncio
async def test_policy_can_declare_404(monkeypatch):
    """策略声明 404 时按 404 隐藏存在性"""
    monkeypatch.setattr(
        enforcer,
        "resolve_policy",
        lambda *_args: PermissionPolicy("org.read", deny_status=404),
    )
    _patch(
        monkeypatch,
        mode=PermissionEnforceMode.ON,
        user=_user(UserRole.USER),
        uow=_FakeUoW(platform_roles=[_platform_role([], UserRole.USER)]),
    )

    with pytest.raises(HTTPException) as error:
        await enforcer.enforce_route_permission(_request())
    assert error.value.status_code == 404


@pytest.mark.asyncio
async def test_feature_gate_keeps_404_before_permission_check(monkeypatch):
    """功能开关关闭时先返回 404，不泄露路由存在性"""
    monkeypatch.setenv("SUBSCRIPTION_PLAN_ENABLED", "off")
    monkeypatch.setattr(enforcer, "get_permission_enforce_mode", lambda: PermissionEnforceMode.ON)

    async def _boom(*_args, **_kwargs):
        raise AssertionError("should not load user")

    monkeypatch.setattr(enforcer, "_load_user", _boom)
    route = next(
        item for item in create_api_routes().routes
        if item.path == "/admin/organizations/{org_id}/subscription"
        and "PUT" in getattr(item, "methods", set())
    )
    request = _request(path="/api/admin/organizations/{org_id}/subscription", method="PUT")
    request.scope["route"] = route

    with pytest.raises(HTTPException) as error:
        await enforcer.enforce_route_permission(request)
    assert error.value.status_code == 404


@pytest.mark.asyncio
async def test_internal_error_fails_closed(monkeypatch):
    """权限查询异常返回 503"""
    _patch(
        monkeypatch,
        mode=PermissionEnforceMode.ON,
        user=_user(),
        uow=_FakeUoW(fail=True),
    )

    with pytest.raises(HTTPException) as error:
        await enforcer.enforce_route_permission(_request())
    assert error.value.status_code == 503


@pytest.mark.asyncio
async def test_platform_admin_readonly_org_routes_pass(monkeypatch):
    """平台管理员持 admin.organizations.read 可跨组织只读查看（免成员关系与组织权限码）"""
    _patch(
        monkeypatch,
        mode=PermissionEnforceMode.ON,
        user=_user(UserRole.ADMIN),
        uow=_FakeUoW(platform_roles=[
            _platform_role(["admin.organizations.read"]),
        ]),
    )

    await enforcer.enforce_route_permission(
        _request(path="/api/admin/organizations/{org_id}/users"),
    )


@pytest.mark.asyncio
async def test_platform_admin_readonly_org_routes_require_org_read_code(monkeypatch):
    """平台管理员缺少 admin.organizations.read 时跨组织只读查看被拒绝"""
    _patch(
        monkeypatch,
        mode=PermissionEnforceMode.ON,
        user=_user(UserRole.ADMIN),
        uow=_FakeUoW(platform_roles=[
            _platform_role(["admin.users.read"]),
        ]),
    )

    with pytest.raises(HTTPException) as error:
        await enforcer.enforce_route_permission(
            _request(path="/api/admin/organizations/{org_id}/users"),
        )
    assert error.value.status_code == 403


@pytest.mark.asyncio
async def test_platform_admin_still_denied_on_org_writes(monkeypatch):
    """平台管理员对组织写操作仍按成员关系拒绝（只读标记不适用写方法）"""
    _patch(
        monkeypatch,
        mode=PermissionEnforceMode.ON,
        user=_user(UserRole.ADMIN),
        uow=_FakeUoW(),
    )

    with pytest.raises(HTTPException) as error:
        await enforcer.enforce_route_permission(
            _request(
                path="/api/admin/organizations/{org_id}/users", method="POST",
                headers={"X-Org-Id": "org-1"},
            ),
        )
    assert error.value.status_code == 403


@pytest.mark.asyncio
async def test_delete_organization_is_super_admin_only(monkeypatch):
    """删除组织为超管专属；平台管理员即使持 admin.users.write 也被拒绝"""
    _patch(
        monkeypatch,
        mode=PermissionEnforceMode.ON,
        user=_user(UserRole.ADMIN),
        uow=_FakeUoW(),
    )

    with pytest.raises(HTTPException) as error:
        await enforcer.enforce_route_permission(
            _request(path="/api/admin/organizations/{org_id}", method="DELETE"),
        )
    assert error.value.status_code == 403


def _unclassified_admin_request(path: str = "/api/admin/unknown-feature", method: str = "GET") -> Request:
    """构造未登记策略的管理前缀请求

    Args:
        path: 请求路径
        method: HTTP 方法
    """
    return _request(path=path, method=method)


@pytest.mark.asyncio
async def test_unclassified_admin_route_passes_when_default_deny_off(monkeypatch):
    """默认拒绝关闭时，未登记的管理路由保持放行"""
    monkeypatch.delenv("AUTHZ_ADMIN_ROUTE_DEFAULT_DENY", raising=False)
    monkeypatch.setattr(enforcer, "get_permission_enforce_mode", lambda: PermissionEnforceMode.ON)

    async def _boom(*_args, **_kwargs):
        raise AssertionError("should not load user")

    monkeypatch.setattr(enforcer, "_load_user", _boom)

    await enforcer.enforce_route_permission(_unclassified_admin_request())


@pytest.mark.asyncio
async def test_unclassified_admin_route_denied_when_default_deny_on(monkeypatch):
    """默认拒绝开启时，未登记的管理路由返回 403"""
    monkeypatch.setenv("AUTHZ_ADMIN_ROUTE_DEFAULT_DENY", "on")
    monkeypatch.setattr(enforcer, "get_permission_enforce_mode", lambda: PermissionEnforceMode.ON)
    monkeypatch.setattr(enforcer, "_load_user", _async_return(_user(UserRole.ADMIN)))

    with pytest.raises(HTTPException) as error:
        await enforcer.enforce_route_permission(_unclassified_admin_request())
    assert error.value.status_code == 403


@pytest.mark.asyncio
async def test_unclassified_admin_route_shadow_only_logs(monkeypatch, caplog):
    """shadow 模式只记录不改变响应"""
    monkeypatch.setenv("AUTHZ_ADMIN_ROUTE_DEFAULT_DENY", "on")
    monkeypatch.setattr(enforcer, "get_permission_enforce_mode", lambda: PermissionEnforceMode.SHADOW)
    monkeypatch.setattr(enforcer, "_load_user", _async_return(_user(UserRole.ADMIN)))

    with caplog.at_level(logging.WARNING, logger=enforcer.logger.name):
        await enforcer.enforce_route_permission(_unclassified_admin_request())

    assert any("unregistered_admin_route" in record.getMessage() for record in caplog.records)


@pytest.mark.asyncio
async def test_exempted_admin_route_passes_with_default_deny_on(monkeypatch):
    """豁免清单内的用户自助路由不受默认拒绝影响"""
    monkeypatch.setenv("AUTHZ_ADMIN_ROUTE_DEFAULT_DENY", "on")
    monkeypatch.setattr(enforcer, "get_permission_enforce_mode", lambda: PermissionEnforceMode.ON)

    async def _boom(*_args, **_kwargs):
        raise AssertionError("should not load user")

    monkeypatch.setattr(enforcer, "_load_user", _boom)

    await enforcer.enforce_route_permission(
        _unclassified_admin_request("/api/app-config/my-models"),
    )


@pytest.mark.asyncio
async def test_super_admin_passes_unclassified_admin_route(monkeypatch):
    """超级管理员不受管理前缀默认拒绝影响"""
    monkeypatch.setenv("AUTHZ_ADMIN_ROUTE_DEFAULT_DENY", "on")
    monkeypatch.setattr(enforcer, "get_permission_enforce_mode", lambda: PermissionEnforceMode.ON)
    monkeypatch.setattr(enforcer, "_load_user", _async_return(_user(UserRole.SUPER_ADMIN)))

    await enforcer.enforce_route_permission(_unclassified_admin_request())


@pytest.mark.asyncio
async def test_non_admin_path_is_not_affected_by_default_deny(monkeypatch):
    """非管理前缀的未登记路由不受默认拒绝影响"""
    monkeypatch.setenv("AUTHZ_ADMIN_ROUTE_DEFAULT_DENY", "on")
    monkeypatch.setattr(enforcer, "get_permission_enforce_mode", lambda: PermissionEnforceMode.ON)
    monkeypatch.setattr(enforcer, "_load_user", _async_return(_user(UserRole.USER)))

    await enforcer.enforce_route_permission(_unclassified_admin_request("/api/sessions"))


@pytest.mark.asyncio
async def test_platform_admin_cannot_call_super_admin_only_route(monkeypatch):
    """平台管理员持有同码也不能调用超管专属路由"""
    monkeypatch.setattr(enforcer, "get_permission_enforce_mode", lambda: PermissionEnforceMode.ON)
    monkeypatch.setattr(enforcer, "_load_user", _async_return(_user(UserRole.ADMIN)))
    monkeypatch.setattr(
        enforcer,
        "get_uow",
        lambda: (_ for _ in ()).throw(AssertionError("should not query grants")),
    )

    with pytest.raises(HTTPException) as error:
        await enforcer.enforce_route_permission(
            _request(path="/api/admin/organizations", method="POST"),
        )
    assert error.value.status_code == 403


@pytest.mark.asyncio
async def test_super_admin_only_route_shadow_only_logs(monkeypatch, caplog):
    """超管专属路由在 shadow 下只记录"""
    monkeypatch.setattr(enforcer, "get_permission_enforce_mode", lambda: PermissionEnforceMode.SHADOW)
    monkeypatch.setattr(enforcer, "_load_user", _async_return(_user(UserRole.ADMIN)))

    with caplog.at_level(logging.WARNING, logger=enforcer.logger.name):
        await enforcer.enforce_route_permission(
            _request(path="/api/admin/organizations", method="POST"),
        )

    assert any("super_admin_only" in record.getMessage() for record in caplog.records)


@pytest.mark.asyncio
async def test_super_admin_passes_super_admin_only_route(monkeypatch):
    """超级管理员可调用超管专属路由"""
    monkeypatch.setattr(enforcer, "get_permission_enforce_mode", lambda: PermissionEnforceMode.ON)
    monkeypatch.setattr(enforcer, "_load_user", _async_return(_user(UserRole.SUPER_ADMIN)))

    await enforcer.enforce_route_permission(
        _request(path="/api/admin/organizations", method="POST"),
    )


@pytest.mark.asyncio
async def test_content_and_drive_routes_align_with_rbac_after_guard_removal(monkeypatch):
    """T6a：内容治理与资料库配额路由仅由策略判定，动作码按路由生效"""
    _patch(
        monkeypatch,
        mode=PermissionEnforceMode.ON,
        user=_user(),
        uow=_FakeUoW(platform_roles=[
            _platform_role(["admin.content.governance.read", "admin.drive.read"]),
        ]),
    )

    await enforcer.enforce_route_permission(_request(path="/api/admin/content/memories"))

    with pytest.raises(HTTPException) as error:
        await enforcer.enforce_route_permission(
            _request(
                path="/api/admin/content/memories/{memory_id}/archive",
                method="POST",
                path_params={"memory_id": "m1"},
            ),
        )
    assert error.value.status_code == 403

    await enforcer.enforce_route_permission(_request(path="/api/admin/drive/users"))

    with pytest.raises(HTTPException) as error:
        await enforcer.enforce_route_permission(
            _request(
                path="/api/admin/drive/users/{user_id}/quota",
                method="PUT",
                path_params={"user_id": "u1"},
            ),
        )
    assert error.value.status_code == 403


@pytest.mark.asyncio
async def test_role_management_routes_follow_role_codes(monkeypatch):
    """平台角色 CRUD 按 admin.roles.write 判定；平台角色授予仍超管专属"""
    _patch(
        monkeypatch,
        mode=PermissionEnforceMode.ON,
        user=_user(),
        uow=_FakeUoW(platform_roles=[
            _platform_role(["admin.roles.write"]),
        ]),
    )

    await enforcer.enforce_route_permission(
        _request(path="/api/admin/roles", method="POST"),
    )
    await enforcer.enforce_route_permission(
        _request(
            path="/api/admin/roles/{role_id}",
            method="PUT",
            path_params={"role_id": "r1"},
        ),
    )
    await enforcer.enforce_route_permission(
        _request(
            path="/api/admin/roles/{role_id}",
            method="DELETE",
            path_params={"role_id": "r1"},
        ),
    )

    with pytest.raises(HTTPException) as error:
        await enforcer.enforce_route_permission(
            _request(
                path="/api/admin/users/{user_id}/roles",
                method="PUT",
                path_params={"user_id": "u1"},
            ),
        )
    assert error.value.status_code == 403

    _patch(
        monkeypatch,
        mode=PermissionEnforceMode.ON,
        user=_user(),
        uow=_FakeUoW(platform_roles=[
            _platform_role(["admin.roles.read", "admin.permissions.read"]),
        ]),
    )

    await enforcer.enforce_route_permission(_request(path="/api/admin/roles"))
    await enforcer.enforce_route_permission(_request(path="/api/admin/permissions"))

    with pytest.raises(HTTPException) as error:
        await enforcer.enforce_route_permission(
            _request(
                path="/api/admin/roles/{role_id}",
                method="PUT",
                path_params={"role_id": "r1"},
            ),
        )
    assert error.value.status_code == 403


@pytest.mark.asyncio
async def test_drive_admin_routes_require_drive_codes(monkeypatch):
    """资料库配额接口按 admin.drive.read / admin.drive.write 判定，页面码不替代动作码"""
    _patch(
        monkeypatch,
        mode=PermissionEnforceMode.ON,
        user=_user(),
        uow=_FakeUoW(platform_roles=[
            _platform_role(["page.admin.drivequota"]),
        ]),
    )

    with pytest.raises(HTTPException) as error:
        await enforcer.enforce_route_permission(_request(path="/api/admin/drive/users"))
    assert error.value.status_code == 403

    _patch(
        monkeypatch,
        mode=PermissionEnforceMode.ON,
        user=_user(),
        uow=_FakeUoW(platform_roles=[
            _platform_role(["admin.drive.read"]),
        ]),
    )

    await enforcer.enforce_route_permission(_request(path="/api/admin/drive/users"))
    await enforcer.enforce_route_permission(_request(path="/api/admin/drive/default-quota"))

    with pytest.raises(HTTPException) as error:
        await enforcer.enforce_route_permission(
            _request(path="/api/admin/drive/default-quota", method="PUT"),
        )
    assert error.value.status_code == 403

    _patch(
        monkeypatch,
        mode=PermissionEnforceMode.ON,
        user=_user(),
        uow=_FakeUoW(platform_roles=[
            _platform_role(["admin.drive.write"]),
        ]),
    )

    with pytest.raises(HTTPException) as error:
        await enforcer.enforce_route_permission(_request(path="/api/admin/drive/users"))
    assert error.value.status_code == 403

    await enforcer.enforce_route_permission(
        _request(
            path="/api/admin/drive/users/{user_id}/quota",
            method="PUT",
            path_params={"user_id": "u1"},
        ),
    )
    await enforcer.enforce_route_permission(
        _request(path="/api/admin/drive/default-quota", method="PUT"),
    )


@pytest.mark.asyncio
async def test_organization_role_permission_catalog_follows_dedicated_code(monkeypatch):
    """组织角色权限目录按 admin.permissions.org.read 判定，其他权限码不可替代"""
    _patch(
        monkeypatch,
        mode=PermissionEnforceMode.ON,
        user=_user(),
        uow=_FakeUoW(platform_roles=[
            _platform_role(["admin.permissions.org.read"]),
        ]),
    )

    await enforcer.enforce_route_permission(
        _request(path="/api/admin/permissions/organization"),
    )

    _patch(
        monkeypatch,
        mode=PermissionEnforceMode.ON,
        user=_user(),
        uow=_FakeUoW(platform_roles=[
            _platform_role(["admin.permissions.read", "admin.roles.read"]),
        ]),
    )

    with pytest.raises(HTTPException) as error:
        await enforcer.enforce_route_permission(
            _request(path="/api/admin/permissions/organization"),
        )
    assert error.value.status_code == 403


@pytest.mark.asyncio
async def test_admin_module_routes_follow_dedicated_codes(monkeypatch):
    """系统管理模块接口按专属读写码判定，MCP/资产路由不再限制超管专属"""
    _patch(
        monkeypatch,
        mode=PermissionEnforceMode.ON,
        user=_user(),
        uow=_FakeUoW(platform_roles=[
            _platform_role([
                "admin.mcp.write",
                "admin.a2a.write",
                "admin.asset.overview.read",
                "admin.asset.orphans.read",
                "admin.asset.orphans.write",
                "admin.content.governance.write",
                "admin.content.review.read",
                "admin.content.review.write",
                "admin.skill.write",
            ]),
        ]),
    )

    await enforcer.enforce_route_permission(
        _request(path="/api/admin/mcp-servers", method="POST"),
    )
    await enforcer.enforce_route_permission(
        _request(path="/api/admin/a2a-servers", method="POST"),
    )
    await enforcer.enforce_route_permission(_request(path="/api/admin/assets/overview"))
    await enforcer.enforce_route_permission(_request(path="/api/admin/assets/orphans"))
    await enforcer.enforce_route_permission(
        _request(path="/api/admin/assets/orphans/skills/archive", method="POST"),
    )
    await enforcer.enforce_route_permission(
        _request(
            path="/api/admin/content/memories/{memory_id}/archive",
            method="POST",
            path_params={"memory_id": "m1"},
        ),
    )
    await enforcer.enforce_route_permission(_request(path="/api/admin/skills/reviews"))
    await enforcer.enforce_route_permission(
        _request(
            path="/api/admin/skills/{skill_id}/publish",
            method="POST",
            path_params={"skill_id": "s1"},
        ),
    )


@pytest.mark.asyncio
async def test_plan_and_subscription_routes_follow_billing_plan_manage(monkeypatch):
    """套餐与订阅接口按 billing.plan.manage 判定：持码平台管理员可调用，缺码拒绝"""
    requests = (
        ("/api/admin/plans", "GET", None),
        ("/api/admin/plans/{plan_key}", "PUT", {"plan_key": "pro"}),
        ("/api/admin/plans/{plan_key}", "DELETE", {"plan_key": "pro"}),
        ("/api/admin/users/{user_id}/subscription", "PUT", {"user_id": "u2"}),
        (
            "/api/admin/organizations/{org_id}/subscription",
            "PUT",
            {"org_id": "org-1"},
        ),
    )
    _patch(
        monkeypatch,
        mode=PermissionEnforceMode.ON,
        user=_user(),
        uow=_FakeUoW(platform_roles=[
            _platform_role(["billing.plan.manage"]),
        ]),
    )

    for path, method, params in requests:
        await enforcer.enforce_route_permission(
            _request(path=path, method=method, path_params=params),
        )

    _patch(
        monkeypatch,
        mode=PermissionEnforceMode.ON,
        user=_user(),
        uow=_FakeUoW(platform_roles=[
            _platform_role(["page.admin.items"]),
        ]),
    )

    for path, method, params in requests:
        with pytest.raises(HTTPException) as error:
            await enforcer.enforce_route_permission(
                _request(path=path, method=method, path_params=params),
            )
        assert error.value.status_code == 403
