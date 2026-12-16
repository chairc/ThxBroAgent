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

"""请求级用户上下文复用测试。"""
import pytest
from fastapi import HTTPException
from starlette.requests import Request

from app.domain.identity.models.user import User, UserRole
from app.interfaces.http import dependencies


class _FakeUserRepository:
    """用户仓储：按请求的用户 ID 返回用户并统计查询次数"""

    def __init__(self, auth_version: int = 0) -> None:
        self._auth_version = auth_version
        self.calls = 0

    async def get_by_id(self, user_id: str):
        """按 ID 构造用户并计数"""
        self.calls += 1
        return User(
            id=user_id, username="tester", role=UserRole.ADMIN,
            auth_version=self._auth_version,
        )


class _FakeUoW:
    """最小工作单元替身"""

    def __init__(self, auth_version: int = 0) -> None:
        self.user = _FakeUserRepository(auth_version)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return False


def _request(**state) -> Request:
    """构造最小请求并写入 request.state

    Args:
        **state: 需要写入 request.state 的字段
    """
    request = Request({
        "type": "http",
        "http_version": "1.1",
        "method": "GET",
        "path": "/api/admin/users",
        "raw_path": b"/api/admin/users",
        "root_path": "",
        "scheme": "http",
        "query_string": b"",
        "headers": [],
        "client": ("test", 50000),
        "server": ("test", 80),
    })
    for key, value in state.items():
        setattr(request.state, key, value)
    return request


def _user(user_id: str = "u1", auth_version: int = 0) -> User:
    """构造已激活用户"""
    return User(
        id=user_id, username="tester", role=UserRole.ADMIN, auth_version=auth_version,
    )


@pytest.mark.asyncio
async def test_middleware_loaded_user_is_reused(monkeypatch):
    """中间件已加载的用户不再重复查库"""
    uow = _FakeUoW()
    monkeypatch.setattr(dependencies, "get_uow", lambda: uow)
    request = _request(user_id="u1", auth_version=0, user=_user())

    user = await dependencies.get_current_user(request, "u1")

    assert user.id == "u1"
    assert uow.user.calls == 0


@pytest.mark.asyncio
async def test_user_is_loaded_once_per_request(monkeypatch):
    """未命中缓存时只加载一次，并回写请求态"""
    uow = _FakeUoW()
    monkeypatch.setattr(dependencies, "get_uow", lambda: uow)
    request = _request(user_id="u1", auth_version=0)

    first = await dependencies.get_current_user(request, "u1")
    second = await dependencies.get_current_user(request, "u1")

    assert first is second
    assert uow.user.calls == 1


@pytest.mark.asyncio
async def test_cached_user_with_stale_token_version_is_rejected(monkeypatch):
    """缓存用户的认证版本与令牌不一致时拒绝"""
    monkeypatch.setattr(dependencies, "get_uow", lambda: _FakeUoW())
    request = _request(user_id="u1", auth_version=1, user=_user(auth_version=2))

    with pytest.raises(HTTPException) as error:
        await dependencies.get_current_user(request, "u1")
    assert error.value.status_code == 401


@pytest.mark.asyncio
async def test_cached_user_for_another_subject_is_not_reused(monkeypatch):
    """请求态缓存的主体与当前 user_id 不一致时重新加载"""
    uow = _FakeUoW()
    monkeypatch.setattr(dependencies, "get_uow", lambda: uow)
    request = _request(user_id="u2", auth_version=0, user=_user("u1"))

    user = await dependencies.get_current_user(request, "u2")

    assert user.id == "u2"
    assert uow.user.calls == 1
