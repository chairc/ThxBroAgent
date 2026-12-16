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

"""Bot 目录服务的属主展示字段测试"""
import pytest

from app.application.bots.registry.service import BotRegistryService
from app.domain.bots.models.bot import (
    BotAclGrant,
    BotDescriptor,
    BotStatus,
    BotTransport,
    BotVisibility,
)
from app.domain.identity.models.user import User, UserRole


class _FakeBotRepository:
    """内存 Bot 仓库替身"""

    def __init__(
            self,
            bots: list[BotDescriptor],
            grants: list[BotAclGrant] | None = None,
    ) -> None:
        self.bots = bots
        self.grants = grants or []

    async def list_visible(self, **kwargs) -> list[BotDescriptor]:
        return self.bots

    async def list_grants_for_bots(self, bot_ids: list[str]) -> dict[str, list[BotAclGrant]]:
        return {bot_id: self.grants for bot_id in bot_ids}


class _FakeUserRepository:
    """内存用户仓库替身"""

    def __init__(self, users: list[User]) -> None:
        self.users = {user.id: user for user in users}

    async def get_by_id(self, user_id: str):
        return self.users.get(user_id)


class _FakeUow:
    def __init__(self, bot_repo: _FakeBotRepository, user_repo: _FakeUserRepository) -> None:
        self.bot = bot_repo
        self.user = user_repo

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False


def _bot(bot_id: str, owner_user_id: str | None) -> BotDescriptor:
    return BotDescriptor(
        id=bot_id,
        slug=f"bot-{bot_id}",
        name=f"Bot {bot_id}",
        owner_user_id=owner_user_id,
        transport=BotTransport.LOCAL,
        visibility=BotVisibility.PRIVATE,
        status=BotStatus.ACTIVE,
    )


def _service(
        bots: list[BotDescriptor],
        users: list[User] | None = None,
) -> BotRegistryService:
    bot_repo = _FakeBotRepository(bots)
    user_repo = _FakeUserRepository(users or [])
    return BotRegistryService(uow_factory=lambda: _FakeUow(bot_repo, user_repo))


@pytest.mark.asyncio
async def test_list_bots_includes_owner_profile():
    owner = User(id="owner", username="alice", display_name="Alice")
    admin = User(username="admin", role=UserRole.SUPER_ADMIN)

    bots = await _service([_bot("b1", "owner")], [owner]).list_bots(admin, scope="all")

    assert bots[0].owner_username == "alice"
    assert bots[0].owner_display_name == "Alice"


@pytest.mark.asyncio
async def test_list_bots_leaves_owner_empty_for_platform_bot():
    admin = User(username="admin", role=UserRole.SUPER_ADMIN)

    bots = await _service([_bot("b1", None)]).list_bots(admin, scope="all")

    assert bots[0].owner_username is None
    assert bots[0].owner_display_name is None
