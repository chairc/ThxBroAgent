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

"""Bot 管理面版本列表读取权限测试"""
import pytest

from app.application.bots.management.service import BotManagementService
from app.application.errors.exceptions import ForbiddenError
from app.domain.bots.models.bot import (
    BotAclGrant,
    BotDescriptor,
    BotStatus,
    BotTransport,
    BotVersionSnapshot,
    BotVisibility,
)
from app.domain.identity.models.user import User, UserRole


class _FakeBotRepository:
    """内存 Bot 仓库替身"""

    def __init__(
            self,
            bot: BotDescriptor,
            grants: list[BotAclGrant] | None = None,
            versions: list[BotVersionSnapshot] | None = None,
    ) -> None:
        self.bot = bot
        self.grants = grants or []
        self.versions = versions or []

    async def get_any(self, bot_id: str) -> BotDescriptor | None:
        return self.bot if self.bot.id == bot_id else None

    async def list_grants(self, bot_id: str) -> list[BotAclGrant]:
        return self.grants

    async def list_versions(self, bot_id: str) -> list[BotVersionSnapshot]:
        return self.versions


class _FakeUow:
    def __init__(self, repo: _FakeBotRepository) -> None:
        self.bot = repo

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False


def _bot(owner_user_id: str) -> BotDescriptor:
    return BotDescriptor(
        id="bot-1",
        slug="analyst",
        name="Analyst",
        owner_user_id=owner_user_id,
        transport=BotTransport.LOCAL,
        visibility=BotVisibility.PRIVATE,
        status=BotStatus.ACTIVE,
    )


def _versions() -> list[BotVersionSnapshot]:
    return [BotVersionSnapshot(id="v1", bot_id="bot-1", version_no=1)]


def _service(repo: _FakeBotRepository) -> BotManagementService:
    return BotManagementService(uow_factory=lambda: _FakeUow(repo))


@pytest.mark.asyncio
async def test_super_admin_can_list_versions_of_others_private_bot():
    repo = _FakeBotRepository(_bot(owner_user_id="owner"), versions=_versions())
    admin = User(username="admin", role=UserRole.SUPER_ADMIN)

    versions = await _service(repo).list_versions(admin, "bot-1")

    assert [version.id for version in versions] == ["v1"]


@pytest.mark.asyncio
async def test_platform_admin_can_list_versions_of_others_private_bot():
    repo = _FakeBotRepository(_bot(owner_user_id="owner"), versions=_versions())
    admin = User(username="admin", role=UserRole.ADMIN)

    versions = await _service(repo).list_versions(admin, "bot-1")

    assert [version.id for version in versions] == ["v1"]


@pytest.mark.asyncio
async def test_regular_user_without_grant_is_still_forbidden():
    repo = _FakeBotRepository(_bot(owner_user_id="owner"), versions=_versions())
    user = User(username="mallory")

    with pytest.raises(ForbiddenError):
        await _service(repo).list_versions(user, "bot-1")


@pytest.mark.asyncio
async def test_owner_can_list_versions():
    repo = _FakeBotRepository(_bot(owner_user_id="owner"), versions=_versions())
    owner = User(id="owner", username="owner")

    versions = await _service(repo).list_versions(owner, "bot-1")

    assert [version.id for version in versions] == ["v1"]
