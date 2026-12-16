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

"""用户助理风格设置服务单元测试。"""
import pytest

from app.application.errors.exceptions import BadRequestError, NotFoundError
from app.application.identity.preferences.service import AssistantStyleService
from app.domain.identity.models.assistant_style import (
    PERSONA_TEXT_MAX,
    AssistantPersonaPreset,
    AssistantTone,
)
from app.domain.identity.models.user import User


class _FakeUserRepository:
    """内存用户仓库替身"""

    def __init__(self, users: list[User] | None = None) -> None:
        self.users: dict[str, User] = {user.id: user for user in (users or [])}
        self.saved: list[User] = []

    async def get_by_id(self, user_id: str):
        return self.users.get(user_id)

    async def save(self, user: User) -> None:
        self.users[user.id] = user
        self.saved.append(user)


class _FakeUow:
    def __init__(self, repo: _FakeUserRepository) -> None:
        self.user = repo

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False


def _service(repo: _FakeUserRepository) -> AssistantStyleService:
    return AssistantStyleService(uow_factory=lambda: _FakeUow(repo))


@pytest.mark.asyncio
async def test_get_returns_defaults_for_user_without_saved_style():
    user = User(username="alice")
    repo = _FakeUserRepository([user])

    style = await _service(repo).get(user.id)

    assert style.tone is AssistantTone.DEFAULT
    assert style.persona_preset is AssistantPersonaPreset.NONE
    assert style.persona_text == ""


@pytest.mark.asyncio
async def test_get_normalizes_dirty_stored_json():
    user = User(username="alice", assistant_style={"tone": "shouty", "persona_preset": "pirate"})
    repo = _FakeUserRepository([user])

    style = await _service(repo).get(user.id)

    assert style.tone is AssistantTone.DEFAULT
    assert style.persona_preset is AssistantPersonaPreset.NONE


@pytest.mark.asyncio
async def test_update_partial_fields_keep_previous_values():
    user = User(username="alice", assistant_style={"tone": "concise", "persona_preset": "engineer"})
    repo = _FakeUserRepository([user])

    style = await _service(repo).update(user.id, {"tone": "warm"})

    assert style.tone is AssistantTone.WARM
    assert style.persona_preset is AssistantPersonaPreset.ENGINEER
    assert repo.saved[-1].assistant_style["tone"] == "warm"
    assert repo.saved[-1].assistant_style["persona_preset"] == "engineer"
    assert style.updated_at is not None


@pytest.mark.asyncio
async def test_update_custom_persona_text_is_saved_and_non_custom_clears_it():
    user = User(username="alice")
    repo = _FakeUserRepository([user])
    service = _service(repo)

    saved = await service.update(
        user.id, {"persona_preset": "custom", "persona_text": "  说话像一位编辑  "},
    )
    assert saved.persona_text == "说话像一位编辑"
    assert repo.saved[-1].assistant_style["persona_text"] == "说话像一位编辑"

    cleared = await service.update(user.id, {"persona_preset": "teacher"})
    assert cleared.persona_preset is AssistantPersonaPreset.TEACHER
    assert cleared.persona_text == ""


@pytest.mark.asyncio
async def test_update_rejects_unknown_tone_and_preset():
    user = User(username="alice")
    service = _service(_FakeUserRepository([user]))

    with pytest.raises(BadRequestError) as tone_error:
        await service.update(user.id, {"tone": "shouty"})
    assert "shouty" in str(tone_error.value.msg)

    with pytest.raises(BadRequestError) as preset_error:
        await service.update(user.id, {"persona_preset": "pirate"})
    assert "pirate" in str(preset_error.value.msg)


@pytest.mark.asyncio
async def test_update_rejects_too_long_persona_text_without_truncating():
    user = User(username="alice")
    repo = _FakeUserRepository([user])
    service = _service(repo)

    with pytest.raises(BadRequestError):
        await service.update(
            user.id,
            {"persona_preset": "custom", "persona_text": "a" * (PERSONA_TEXT_MAX + 1)},
        )
    assert repo.saved == []


@pytest.mark.asyncio
async def test_update_allows_empty_custom_text():
    user = User(username="alice")
    service = _service(_FakeUserRepository([user]))

    saved = await service.update(user.id, {"persona_preset": "custom", "persona_text": "   "})

    assert saved.persona_preset is AssistantPersonaPreset.CUSTOM
    assert saved.persona_text == ""


@pytest.mark.asyncio
async def test_missing_user_raises_not_found_on_read_and_write():
    service = _service(_FakeUserRepository())

    with pytest.raises(NotFoundError):
        await service.get("missing")
    with pytest.raises(NotFoundError):
        await service.update("missing", {"tone": "concise"})


@pytest.mark.asyncio
async def test_update_round_trips_through_storage_payload():
    user = User(username="alice")
    repo = _FakeUserRepository([user])
    service = _service(repo)

    await service.update(user.id, {"tone": "humorous", "persona_preset": "buddy"})
    reloaded = await service.get(user.id)

    assert reloaded.tone is AssistantTone.HUMOROUS
    assert reloaded.persona_preset is AssistantPersonaPreset.BUDDY
    assert reloaded.updated_at is not None
