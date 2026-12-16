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

"""OIDC 用户开通与本地绑定策略单元测试。"""
import pytest

from app.application.errors.exceptions import BadRequestError
from app.application.identity.user.service import UserService
from app.core.config import get_settings
from app.domain.identity.models.user import User, UserRole
from app.domain.identity.models.oidc import OidcUserClaims

_ISSUER = "https://idp.example.com/realms/main"


class FakeUserRepository:
    def __init__(self) -> None:
        self.users: dict[str, User] = {}

    async def save(self, user: User) -> None:
        self.users[user.id] = user

    async def get_by_sso_user_id(self, sso_user_id: str):
        return next((u for u in self.users.values() if u.sso_user_id == sso_user_id), None)

    async def get_by_phone(self, phone: str):
        return next((u for u in self.users.values() if u.phone == phone), None)

    async def get_by_username(self, username: str):
        return next((u for u in self.users.values() if u.username == username), None)


class FakeUow:
    def __init__(self, repo: FakeUserRepository) -> None:
        self.user = repo

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False


class FakeBlacklist:
    async def add(self, token: str, expire_seconds: int) -> None:
        pass

    async def is_blacklisted(self, token: str) -> bool:
        return False


def _service(repo: FakeUserRepository) -> UserService:
    return UserService(
        uow_factory=lambda: FakeUow(repo),
        token_blacklist=FakeBlacklist(),
    )


def _claims(**overrides) -> OidcUserClaims:
    data = {
        "subject": "user-1",
        "issuer": _ISSUER,
        "username": "alice",
        "real_name": "Alice",
        "mobile": "13800000000",
        "email": "alice@example.com",
        "avatar": "https://avatar",
    }
    data.update(overrides)
    return OidcUserClaims(**data)


@pytest.mark.asyncio
async def test_new_user_is_created_disabled_and_bound_to_issuer_subject():
    repo = FakeUserRepository()
    with pytest.raises(BadRequestError):
        await _service(repo).login_with_sso_user(_claims())

    user = next(iter(repo.users.values()))
    assert user.role == UserRole.USER
    assert user.is_active is False
    assert user.sso_user_id == f"{_ISSUER}#user-1"
    assert user.email == "alice@example.com"


@pytest.mark.asyncio
async def test_super_admin_phone_is_enabled_and_promoted():
    repo = FakeUserRepository()
    phone = get_settings().super_admin_phone
    user, _, _ = await _service(repo).login_with_sso_user(_claims(mobile=phone))

    assert user.role == UserRole.SUPER_ADMIN
    assert user.is_active is True


@pytest.mark.asyncio
async def test_legacy_sso_user_id_is_rebound_by_phone():
    repo = FakeUserRepository()
    legacy = User(username="legacy", phone="13800000000", sso_user_id="legacy-iam-id", is_active=True)
    repo.users[legacy.id] = legacy

    user, _, _ = await _service(repo).login_with_sso_user(_claims())

    assert user.id == legacy.id
    assert user.sso_user_id == f"{_ISSUER}#user-1"


@pytest.mark.asyncio
async def test_phone_bound_to_other_issuer_subject_is_rejected():
    repo = FakeUserRepository()
    other = User(
        username="other", phone="13800000000",
        sso_user_id="https://other-idp.example.com#user-9",
        is_active=True,
    )
    repo.users[other.id] = other

    with pytest.raises(BadRequestError):
        await _service(repo).login_with_sso_user(_claims())


@pytest.mark.asyncio
async def test_disabled_user_cannot_login():
    repo = FakeUserRepository()
    existing = User(
        username="alice", phone="13800000000",
        sso_user_id=f"{_ISSUER}#user-1", is_active=False,
    )
    repo.users[existing.id] = existing

    with pytest.raises(BadRequestError):
        await _service(repo).login_with_sso_user(_claims())
