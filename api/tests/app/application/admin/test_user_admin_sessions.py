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

"""用户管理子服务：目标用户会话列表的角色边界测试。"""
from types import SimpleNamespace

import pytest

from app.application.admin.services.user_admin_service import UserAdminService
from app.application.errors.exceptions import ForbiddenError, NotFoundError
from app.domain.identity.models.user import User, UserRole
from app.domain.sessions.models.session import Session


class _FakeUoW:
    """仅提供用户与会话查询的最小 UoW 替身"""

    def __init__(self, users: list[User], sessions: dict[str, list[Session]]) -> None:
        self._users = users
        self._sessions = sessions
        self.user = SimpleNamespace(get_by_id=self.get_user)
        self.session = SimpleNamespace(get_all_by_user=self.get_sessions)

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def get_user(self, user_id: str):
        return next((user for user in self._users if user.id == user_id), None)

    async def get_sessions(self, user_id: str):
        return self._sessions.get(user_id, [])


def _service(uow: _FakeUoW) -> UserAdminService:
    return UserAdminService(lambda: uow, asset_service=object())


def _uow() -> _FakeUoW:
    sessions = {
        "u2": [Session(id="s1", user_id="u2", title="User session", latest_message="hello")],
        "a2": [Session(id="s2", user_id="a2", title="Admin session")],
        "root": [Session(id="s3", user_id="root", title="Root session")],
    }
    return _FakeUoW(
        users=[
            User(id="a1", username="platform-admin", role=UserRole.ADMIN),
            User(id="root", username="root", role=UserRole.SUPER_ADMIN),
            User(id="u2", username="alice", role=UserRole.USER),
            User(id="a2", username="other-admin", role=UserRole.ADMIN),
        ],
        sessions=sessions,
    )


@pytest.mark.asyncio
async def test_platform_admin_can_list_regular_and_admin_sessions():
    service = _service(_uow())
    operator = User(id="a1", username="platform-admin", role=UserRole.ADMIN)

    user_sessions = await service.list_user_sessions("u2", operator)
    admin_sessions = await service.list_user_sessions("a2", operator)

    assert [session.id for session in user_sessions] == ["s1"]
    assert [session.id for session in admin_sessions] == ["s2"]


@pytest.mark.asyncio
async def test_platform_admin_cannot_list_super_admin_sessions():
    service = _service(_uow())
    operator = User(id="a1", username="platform-admin", role=UserRole.ADMIN)

    with pytest.raises(ForbiddenError):
        await service.list_user_sessions("root", operator)


@pytest.mark.asyncio
async def test_super_admin_can_list_super_admin_sessions():
    service = _service(_uow())
    operator = User(id="root2", username="root2", role=UserRole.SUPER_ADMIN)

    sessions = await service.list_user_sessions("root", operator)

    assert [session.id for session in sessions] == ["s3"]


@pytest.mark.asyncio
async def test_missing_target_user_raises_not_found():
    service = _service(_uow())
    operator = User(id="a1", username="platform-admin", role=UserRole.ADMIN)

    with pytest.raises(NotFoundError):
        await service.list_user_sessions("missing", operator)
