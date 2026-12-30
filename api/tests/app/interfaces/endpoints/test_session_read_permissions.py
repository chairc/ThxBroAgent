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

"""会话跨用户只读权限规则测试。

覆盖角色矩阵：超管可读任意会话；平台管理员可读非超管属主的会话，
不可读超管属主的会话；普通用户仅可读本人会话；写接口不传放行标记。
"""
from types import SimpleNamespace

import pytest

from app.application.errors.exceptions import BadRequestError, ModelNotConfiguredError, NotFoundError
from app.domain.identity.models.user import UserRole
from app.domain.sessions.models.session import Session
from app.interfaces.http.sessions import _session_common, session_routes, session_vnc_routes
from app.interfaces.http.sessions._session_common import _validate_session_ownership


class _FakeSessionService:
    """仅提供 get_session 的会话服务替身"""

    def __init__(self, session: Session | None) -> None:
        self._session = session

    async def get_session(self, session_id: str) -> Session | None:
        return self._session if session_id == (self._session.id if self._session else None) else None


def _service(user_id: str = "u1") -> _FakeSessionService:
    return _FakeSessionService(Session(id="s1", user_id=user_id))


def _role_map(monkeypatch, roles: dict[str, UserRole]) -> None:
    async def _fake_get_role(user_id: str):
        return roles.get(user_id)

    monkeypatch.setattr(_session_common, "_get_user_role", _fake_get_role)


@pytest.mark.asyncio
async def test_owner_can_access_own_session():
    await _validate_session_ownership(_service("u1"), "s1", "u1", allow_cross_user_read=True)


@pytest.mark.asyncio
@pytest.mark.parametrize("owner_role", [UserRole.USER, UserRole.ADMIN])
async def test_platform_admin_can_read_non_super_admin_session(monkeypatch, owner_role):
    _role_map(monkeypatch, {"a1": UserRole.ADMIN, "owner": owner_role})

    await _validate_session_ownership(_service("owner"), "s1", "a1", allow_cross_user_read=True)


@pytest.mark.asyncio
async def test_platform_admin_cannot_read_super_admin_session(monkeypatch):
    _role_map(monkeypatch, {"a1": UserRole.ADMIN, "root": UserRole.SUPER_ADMIN})

    with pytest.raises(BadRequestError):
        await _validate_session_ownership(
            _service("root"), "s1", "a1", allow_cross_user_read=True,
        )


@pytest.mark.asyncio
async def test_super_admin_can_read_super_admin_session(monkeypatch):
    _role_map(monkeypatch, {"root1": UserRole.SUPER_ADMIN, "root2": UserRole.SUPER_ADMIN})

    await _validate_session_ownership(
        _service("root2"), "s1", "root1", allow_cross_user_read=True,
    )


@pytest.mark.asyncio
async def test_normal_user_cannot_read_other_session(monkeypatch):
    _role_map(monkeypatch, {"u2": UserRole.USER, "u3": UserRole.USER})

    with pytest.raises(BadRequestError):
        await _validate_session_ownership(
            _service("u3"), "s1", "u2", allow_cross_user_read=True,
        )


@pytest.mark.asyncio
async def test_platform_admin_cannot_cross_user_without_read_flag(monkeypatch):
    """写接口默认不放行跨用户访问"""
    _role_map(monkeypatch, {"a1": UserRole.ADMIN, "u2": UserRole.USER})

    with pytest.raises(BadRequestError):
        await _validate_session_ownership(_service("u2"), "s1", "a1")


@pytest.mark.asyncio
async def test_owner_role_lookup_failure_is_denied(monkeypatch):
    """属主角色查询失败（返回 None）按拒绝处理"""
    _role_map(monkeypatch, {"a1": UserRole.ADMIN})

    with pytest.raises(BadRequestError):
        await _validate_session_ownership(
            _service("missing-owner"), "s1", "a1", allow_cross_user_read=True,
        )


@pytest.mark.asyncio
async def test_missing_session_raises_not_found():
    service = SimpleNamespace(get_session=lambda session_id: _async_none())

    with pytest.raises(NotFoundError):
        await _validate_session_ownership(service, "missing", "u1", allow_cross_user_read=True)


async def _async_none():
    return None


class _FakeWebSocket:
    """VNC 握手前关闭断言用最小 WebSocket 替身"""

    def __init__(self) -> None:
        self.query_params = {"token": "access-token"}
        self.headers = {"sec-websocket-protocol": "binary"}
        self.accepted = False
        self.closed: list[tuple[int, str]] = []

    async def accept(self, subprotocol: str | None = None) -> None:
        self.accepted = True

    async def close(self, code: int = 1000, reason: str = "") -> None:
        self.closed.append((code, reason))


@pytest.mark.asyncio
async def test_vnc_ownership_denied_closes_before_accept(monkeypatch):
    """VNC 连接在握手前执行归属校验，越权直接 1008 拒绝"""
    ws = _FakeWebSocket()

    async def _deny(*args, **kwargs):
        raise BadRequestError("You cannot access this session")

    monkeypatch.setattr(session_vnc_routes, "_validate_token_type", lambda token, expected: "a1")
    monkeypatch.setattr(session_vnc_routes, "_validate_session_ownership", _deny)

    await session_vnc_routes.vnc_websocket(ws, "s1", session_service=object())

    assert ws.accepted is False
    assert ws.closed == [(1008, "You cannot access this session")]


@pytest.mark.asyncio
async def test_optional_agent_service_degrades_when_no_model(monkeypatch):
    """未配置可用模型时, 会话查看等非对话功能返回None而非抛错"""
    async def _raise_no_model():
        raise ModelNotConfiguredError("No model is configured")

    monkeypatch.setattr(session_routes, "get_agent_service", _raise_no_model)

    assert await session_routes._get_optional_agent_service() is None
