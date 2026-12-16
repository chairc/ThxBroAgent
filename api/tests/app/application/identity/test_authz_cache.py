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

"""授权权限快照缓存测试。

覆盖开关关闭与现状一致、命中跳过数据库、未命中回源并写入、版本失效、
Redis 断连回源，以及开启缓存后数据库故障仍 fail-closed 返回 503。
"""
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from prometheus_client import REGISTRY
from starlette.requests import Request

from app.application.identity.authz_snapshot_service import AuthzSnapshotService
from app.core.features import PermissionEnforceMode
from app.domain.identity.models.role import Role, UserRoleAssignment
from app.domain.identity.models.user import User, UserRole
from app.infrastructure.storage import authz_snapshot_cache as cache_module
from app.infrastructure.storage.authz_snapshot_cache import (
    RedisAuthzSnapshotCache,
    build_authz_snapshot_key,
)
from app.interfaces.http.authz import enforcer


class _Cache:
    """权限快照缓存替身（按身份四元组存取）"""

    def __init__(self, values=None) -> None:
        self.values = dict(values or {})
        self.gets = []
        self.sets = []

    async def get(self, *, user_id, authz_version, scope, org_id):
        self.gets.append((user_id, authz_version, scope, org_id))
        return self.values.get((user_id, authz_version, scope, org_id))

    async def set(self, *, user_id, authz_version, scope, org_id, codes):
        self.sets.append((user_id, authz_version, scope, org_id, list(codes)))
        self.values[(user_id, authz_version, scope, org_id)] = list(codes)


class _AccessControl:
    """授予仓储替身：记录查询次数，可模拟数据库故障"""

    def __init__(self, assignments=None, platform_roles=None, fail=False) -> None:
        self.assignments = list(assignments or [])
        self.platform_roles = list(platform_roles or [])
        self.fail = fail
        self.calls = 0

    async def list_user_assignments(self, _user_id):
        self.calls += 1
        if self.fail:
            raise RuntimeError("db down")
        return self.assignments

    async def list_platform_roles(self):
        self.calls += 1
        if self.fail:
            raise RuntimeError("db down")
        return self.platform_roles


class _UoW:
    """最小 UoW 替身"""

    def __init__(self, access_control=None, fail=False) -> None:
        self.access_control = access_control or _AccessControl()
        self.fail = fail

    async def __aenter__(self):
        if self.fail:
            raise RuntimeError("db down")
        return self

    async def __aexit__(self, *_args):
        return False


class _DictRedis:
    """内存 Redis 替身"""

    def __init__(self, data=None) -> None:
        self.data = dict(data or {})

    async def get(self, key):
        return self.data.get(key)

    async def set(self, key, value, ex=None):
        self.data[key] = value


class _BrokenRedisClient:
    """断连的 Redis 客户端"""

    async def get(self, _key):
        raise ConnectionError("redis down")

    async def set(self, *_args, **_kwargs):
        raise ConnectionError("redis down")


def _user(user_id: str = "u1", authz_version: int = 1) -> User:
    """构造用户"""
    return User(
        id=user_id, username="tester", role=UserRole.ADMIN,
        authz_version=authz_version,
    )


def _assignment(codes, org_id=None) -> UserRoleAssignment:
    """构造角色授予"""
    return UserRoleAssignment(
        role=Role(key="member", name="Member", permission_codes=list(codes)),
        org_id=org_id,
    )


@pytest.fixture(autouse=True)
def _reset_cache_warnings():
    """每个用例重置缓存告警去重集合"""
    cache_module._warned_operations.clear()
    yield
    cache_module._warned_operations.clear()


@pytest.mark.asyncio
async def test_flag_off_uses_database_without_touching_cache(monkeypatch):
    """开关关闭时不访问缓存，查询路径与改造前一致"""
    monkeypatch.delenv("AUTHZ_REDIS_CACHE_ENABLED", raising=False)
    cache = _Cache()
    access = _AccessControl(assignments=[_assignment(["asset.mcp.read"])])

    codes = await AuthzSnapshotService(cache=cache).resolve_scoped_codes(
        uow=_UoW(access), user=_user(), scope="platform", org_id=None,
    )

    assert codes == ["asset.mcp.read"]
    assert access.calls == 2
    assert cache.gets == []
    assert cache.sets == []


@pytest.mark.asyncio
async def test_cache_hit_skips_database(monkeypatch):
    """命中版本化快照后不再查询授予表"""
    monkeypatch.setenv("AUTHZ_REDIS_CACHE_ENABLED", "on")
    cache = _Cache(values={("u1", 2, "platform", None): ["admin.users.read"]})
    access = _AccessControl(fail=True)

    codes = await AuthzSnapshotService(cache=cache).resolve_scoped_codes(
        uow=_UoW(access), user=_user(authz_version=2), scope="platform", org_id=None,
    )

    assert codes == ["admin.users.read"]
    assert access.calls == 0
    assert cache.sets == []


@pytest.mark.asyncio
async def test_cache_miss_loads_database_and_stores_snapshot(monkeypatch):
    """未命中时回源数据库并按版本写入快照"""
    monkeypatch.setenv("AUTHZ_REDIS_CACHE_ENABLED", "on")
    cache = _Cache()
    access = _AccessControl(assignments=[
        _assignment(["org.read", "org.member.remove"], org_id="org-1"),
    ])

    codes = await AuthzSnapshotService(cache=cache).resolve_scoped_codes(
        uow=_UoW(access), user=_user(authz_version=3),
        scope="organization", org_id="org-1",
    )

    assert codes == ["org.member.remove", "org.read"]
    assert cache.sets == [
        ("u1", 3, "organization", "org-1", ["org.member.remove", "org.read"]),
    ]


@pytest.mark.asyncio
async def test_version_change_invalidates_stale_snapshot(monkeypatch):
    """授权版本递增后旧快照不再命中"""
    monkeypatch.setenv("AUTHZ_REDIS_CACHE_ENABLED", "on")
    cache = _Cache(values={("u1", 1, "platform", None): ["legacy.code"]})
    access = _AccessControl(assignments=[_assignment(["asset.mcp.read"])])

    codes = await AuthzSnapshotService(cache=cache).resolve_scoped_codes(
        uow=_UoW(access), user=_user(authz_version=2), scope="platform", org_id=None,
    )

    assert codes == ["asset.mcp.read"]
    assert access.calls == 2
    assert cache.sets == [("u1", 2, "platform", None, ["asset.mcp.read"])]


@pytest.mark.asyncio
async def test_redis_failure_falls_back_to_database(monkeypatch):
    """Redis 断连时适配器按未命中处理，不阻断鉴权"""
    monkeypatch.setattr(
        cache_module,
        "get_redis",
        lambda: SimpleNamespace(client=_BrokenRedisClient()),
    )
    cache = RedisAuthzSnapshotCache()

    cached = await cache.get(
        user_id="u1", authz_version=1, scope="platform", org_id=None,
    )
    await cache.set(
        user_id="u1", authz_version=1, scope="platform", org_id=None,
        codes=["asset.mcp.read"],
    )

    assert cached is None


def _request(path: str = "/api/admin/users") -> Request:
    """构造最小可用 HTTP 请求"""
    scope = {
        "type": "http",
        "http_version": "1.1",
        "method": "GET",
        "path": path,
        "raw_path": path.encode(),
        "root_path": "",
        "scheme": "http",
        "query_string": b"",
        "headers": [],
        "client": ("test", 50000),
        "server": ("test", 80),
        "path_params": {},
        "route": SimpleNamespace(path_format=path.removeprefix("/api")),
    }
    request = Request(scope)
    request.state.user_id = "u1"
    return request


def _async_return(value):
    """构造返回固定值的异步函数"""
    async def _inner(*_args, **_kwargs):
        return value
    return _inner


def _patch_enforcer(monkeypatch, *, uow, cache) -> None:
    """替换执行依赖的用户、UoW 与快照服务

    Args:
        monkeypatch: pytest monkeypatch
        uow: UoW 替身
        cache: 快照缓存替身
    """
    monkeypatch.setattr(
        enforcer, "get_permission_enforce_mode", lambda: PermissionEnforceMode.ON,
    )
    monkeypatch.setattr(enforcer, "_load_user", _async_return(_user(authz_version=2)))
    monkeypatch.setattr(enforcer, "get_uow", lambda: uow)
    monkeypatch.setattr(
        enforcer,
        "get_authz_snapshot_service",
        lambda: AuthzSnapshotService(cache=cache),
    )


@pytest.mark.asyncio
async def test_enforcer_uses_cached_snapshot_without_grant_queries(monkeypatch):
    """开启缓存后，命中快照即可放行且不查询授予表"""
    monkeypatch.setenv("AUTHZ_REDIS_CACHE_ENABLED", "on")
    cache = _Cache(values={("u1", 2, "platform", None): ["admin.users.read"]})

    _patch_enforcer(
        monkeypatch, uow=_UoW(_AccessControl(fail=True)), cache=cache,
    )

    await enforcer.enforce_route_permission(_request())


@pytest.mark.asyncio
async def test_enforcer_fails_closed_when_database_unavailable_with_cache_on(monkeypatch):
    """开启缓存但未命中时数据库故障仍返回 503"""
    monkeypatch.setenv("AUTHZ_REDIS_CACHE_ENABLED", "on")
    _patch_enforcer(monkeypatch, uow=_UoW(fail=True), cache=_Cache())

    with pytest.raises(HTTPException) as error:
        await enforcer.enforce_route_permission(_request())
    assert error.value.status_code == 503


@pytest.mark.asyncio
async def test_two_instances_share_versioned_snapshot_and_revocation(monkeypatch):
    """多实例共享同一 Redis 快照：撤权递增版本后两个实例都不再命中旧码"""
    monkeypatch.setenv("AUTHZ_REDIS_CACHE_ENABLED", "on")
    cache = _Cache()
    instance_a = AuthzSnapshotService(cache=cache)
    instance_b = AuthzSnapshotService(cache=cache)
    access = _AccessControl(assignments=[_assignment(["admin.users.read"])])

    first = await instance_a.resolve_scoped_codes(
        uow=_UoW(access), user=_user(authz_version=1), scope="platform", org_id=None,
    )
    second = await instance_b.resolve_scoped_codes(
        uow=_UoW(access), user=_user(authz_version=1), scope="platform", org_id=None,
    )
    assert first == second == ["admin.users.read"]

    # 另一实例完成撤权并递增版本后，两个实例都按新版本回源
    revoked = _AccessControl(assignments=[])
    after_a = await instance_a.resolve_scoped_codes(
        uow=_UoW(revoked), user=_user(authz_version=2), scope="platform", org_id=None,
    )
    after_b = await instance_b.resolve_scoped_codes(
        uow=_UoW(revoked), user=_user(authz_version=2), scope="platform", org_id=None,
    )

    assert after_a == after_b == []
    assert ("u1", 1, "platform", None) in cache.values
    assert ("u1", 2, "platform", None) in cache.values


def _metric(name: str, labels: dict) -> float:
    """读取 Prometheus 计数器当前值（不存在按 0）"""
    return REGISTRY.get_sample_value(name, labels) or 0.0


@pytest.mark.asyncio
async def test_resolve_metrics_record_database_and_cache_sources(monkeypatch):
    """解析来源分别计数：未命中回源 database，命中共存 cache"""
    monkeypatch.setenv("AUTHZ_REDIS_CACHE_ENABLED", "on")
    cache = _Cache(
        values={("u1", 2, "platform", None): ["admin.users.read"]},
    )
    service = AuthzSnapshotService(cache=cache)
    access = _AccessControl(assignments=[_assignment(["asset.mcp.read"])])

    db_before = _metric("authz_permission_resolve_total", {"source": "database"})
    cache_before = _metric("authz_permission_resolve_total", {"source": "cache"})

    await service.resolve_scoped_codes(
        uow=_UoW(access), user=_user(authz_version=1), scope="platform", org_id=None,
    )
    await service.resolve_scoped_codes(
        uow=_UoW(access), user=_user(authz_version=2), scope="platform", org_id=None,
    )

    assert _metric("authz_permission_resolve_total", {"source": "database"}) - db_before == 1
    assert _metric("authz_permission_resolve_total", {"source": "cache"}) - cache_before == 1


@pytest.mark.asyncio
async def test_snapshot_cache_metrics_record_hit_miss_and_errors(monkeypatch):
    """缓存适配器按 hit / miss / 读写异常分别计数"""
    fake_redis = _DictRedis()
    monkeypatch.setattr(
        cache_module, "get_redis", lambda: SimpleNamespace(client=fake_redis),
    )
    cache = RedisAuthzSnapshotCache()
    miss_before = _metric("authz_snapshot_cache_total", {"result": "miss"})
    hit_before = _metric("authz_snapshot_cache_total", {"result": "hit"})

    await cache.get(user_id="u1", authz_version=1, scope="platform", org_id=None)
    await cache.set(
        user_id="u1", authz_version=1, scope="platform", org_id=None,
        codes=["asset.mcp.read"],
    )
    await cache.get(user_id="u1", authz_version=1, scope="platform", org_id=None)

    assert _metric("authz_snapshot_cache_total", {"result": "miss"}) - miss_before == 1
    assert _metric("authz_snapshot_cache_total", {"result": "hit"}) - hit_before == 1

    monkeypatch.setattr(
        cache_module,
        "get_redis",
        lambda: SimpleNamespace(client=_BrokenRedisClient()),
    )
    read_before = _metric("authz_snapshot_cache_total", {"result": "read_error"})
    write_before = _metric("authz_snapshot_cache_total", {"result": "write_error"})
    await cache.get(user_id="u1", authz_version=1, scope="platform", org_id=None)
    await cache.set(
        user_id="u1", authz_version=1, scope="platform", org_id=None,
        codes=["asset.mcp.read"],
    )

    assert _metric("authz_snapshot_cache_total", {"result": "read_error"}) - read_before == 1
    assert _metric("authz_snapshot_cache_total", {"result": "write_error"}) - write_before == 1


def test_snapshot_key_is_versioned_by_scope_and_org():
    """缓存键包含版本、作用域与组织，平台作用域使用 none 占位"""
    assert build_authz_snapshot_key(
        user_id="u1", authz_version=4, scope="platform", org_id=None,
    ) == "authz:v1:u1:v4:platform:none"
    assert build_authz_snapshot_key(
        user_id="u1", authz_version=4, scope="organization", org_id="org-1",
    ) == "authz:v1:u1:v4:organization:org-1"
