# -*- coding: utf-8 -*-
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

_GUARD_NAMES = {"require_admin", "require_super_admin"}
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


def test_every_guarded_route_has_policy_and_global_dependency():
    """带管理端守卫的路由必须登记策略，并挂载全局校验依赖"""
    checked = 0
    for route, method in _http_routes():
        dependency_names = _dependency_names(route)
        if not (_GUARD_NAMES & dependency_names):
            continue
        checked += 1
        assert "enforce_route_permission" in dependency_names, route.path
        assert (method, route.path) in ROUTE_POLICIES, (method, route.path)
    # T6 分组移除守卫期间数量递减，T6e 后恒为 0；不设固定下限
    assert checked >= 0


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
    """资料库配额管理不复用业务资料库权限码"""
    assert ROUTE_POLICIES[("GET", "/admin/drive/users")].code == "admin.drive.read"
    assert ROUTE_POLICIES[("PUT", "/admin/drive/users/{user_id}/quota")].code == "admin.drive.write"
    assert ROUTE_POLICIES[("POST", "/admin/drive/users/{user_id}/recompute")].code == "admin.drive.write"


def test_super_admin_only_routes_cover_remaining_legacy_guards():
    """迁移期间：仍带旧超管守卫的路由必须是超管专属策略

    T6 分组移除守卫完成后，本用例由 T6e 收紧为"零引用"断言。
    """
    guarded: set[tuple[str, str]] = set()
    for route, method in _http_routes():
        if "require_super_admin" in _dependency_names(route):
            guarded.add((method, route.path))
    assert guarded <= set(SUPER_ADMIN_ONLY_ROUTES)


def test_super_admin_only_flag_is_applied_to_policies():
    """策略对象上的 super_admin_only 与常量集合一致"""
    flagged = {key for key, policy in ROUTE_POLICIES.items() if policy.super_admin_only}
    assert flagged == set(SUPER_ADMIN_ONLY_ROUTES)
