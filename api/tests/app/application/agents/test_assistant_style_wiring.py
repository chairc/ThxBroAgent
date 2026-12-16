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

"""设置-个性化（回复风格与人设）装配单元测试。

覆盖三件事：默认设置下提示词零注入；配置风格后注入用户风格块且顺序在 Bot 人设
之后；直答请求体按「风格块 → 语言块 → 原文」前置。
"""
from types import SimpleNamespace
from typing import Any

import pytest

from app.application.agents.direct_reply.runner import DirectReplyRunner
from app.application.agents.runtime.shared import _merge_persona_blocks
from app.application.agents.task.factory import TaskFactoryMixin
from app.domain.sessions.models.event import MessageEvent


class _FakeUserRepository:
    def __init__(self, user: Any = None, raises: bool = False) -> None:
        self._user = user
        self._raises = raises

    async def get_by_id(self, user_id: str):
        if self._raises:
            raise RuntimeError("db down")
        return self._user


class _FakeSessionRepository:
    def __init__(self) -> None:
        self.history: list[dict] = []

    async def get_recent_dialog_messages(self, session_id: str, limit: int = 40):
        return self.history


class _FakeUow:
    def __init__(self, user_repo: _FakeUserRepository, session_repo: _FakeSessionRepository) -> None:
        self.user = user_repo
        self.session = session_repo

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False


class _Host(TaskFactoryMixin):
    """仅承载 mixin 方法的最小宿主"""


def _host(user: Any = None, raises: bool = False) -> _Host:
    session_repo = _FakeSessionRepository()
    user_repo = _FakeUserRepository(user=user, raises=raises)
    host = _Host.__new__(_Host)
    host._uow_factory = lambda: _FakeUow(user_repo, session_repo)
    return host


def _session() -> SimpleNamespace:
    return SimpleNamespace(id="s1", user_id="u1")


def _message(text: str) -> MessageEvent:
    return MessageEvent(role="user", message=text)


class _RecordingLLM:
    def __init__(self) -> None:
        self.messages: list[list[dict]] = []

    async def invoke(self, messages, tools=None, response_format=None):
        self.messages.append(messages)
        return {"content": "ok"}


@pytest.mark.asyncio
async def test_default_style_produces_empty_block():
    user = SimpleNamespace(assistant_style={})
    host = _host(user)

    block = await host._load_user_style_block(_session(), _message("hello"))

    assert block == ""


@pytest.mark.asyncio
async def test_configured_style_builds_block_in_working_language():
    user = SimpleNamespace(
        assistant_style={"tone": "concise", "persona_preset": "engineer"},
    )

    zh_block = await _host(user)._load_user_style_block(_session(), _message("帮我写个脚本"))
    en_block = await _host(user)._load_user_style_block(_session(), _message("write me a script"))

    assert zh_block.startswith("<thxbro_style>")
    assert "简洁" in zh_block
    assert "Senior engineer" in en_block


@pytest.mark.asyncio
async def test_missing_user_or_failure_skips_injection():
    assert await _host(None)._load_user_style_block(_session(), _message("hi")) == ""
    assert await _host(raises=True)._load_user_style_block(_session(), _message("hi")) == ""


def test_style_block_is_merged_after_bot_persona():
    style_block = "<thxbro_style>\n风格\n</thxbro_style>"

    merged = _merge_persona_blocks(
        _merge_persona_blocks("<bot_identity>\nBot\n</bot_identity>", "<group/>"),
        style_block,
    )

    assert merged is not None
    assert merged.index("<bot_identity>") < merged.index("<group/>") < merged.index(style_block)


@pytest.mark.asyncio
async def test_direct_reply_without_style_keeps_previous_request_shape():
    llm = _RecordingLLM()
    runner = DirectReplyRunner(
        uow_factory=lambda: _FakeUow(_FakeUserRepository(), _FakeSessionRepository()),
        llm=llm,
        session_id="s1",
    )

    await runner._generate_reply("hello")

    content = llm.messages[0][0]["content"]
    assert "<thxbro_style>" not in content
    assert "hello" in content


@pytest.mark.asyncio
async def test_direct_reply_prepends_style_block_before_language_block():
    llm = _RecordingLLM()
    style_block = "<thxbro_style>\nTone: concise\n</thxbro_style>"
    runner = DirectReplyRunner(
        uow_factory=lambda: _FakeUow(_FakeUserRepository(), _FakeSessionRepository()),
        llm=llm,
        session_id="s1",
        style_block=style_block,
    )

    await runner._generate_reply("hello")

    content = llm.messages[0][0]["content"]
    assert content.index(style_block) < content.index("<working_language>")
    assert content.index("<working_language>") < content.index("hello")
