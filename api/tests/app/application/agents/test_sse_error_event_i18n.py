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

"""SSE 失败事件的 hint 随执行语言渲染（`_persist_round_error` 语言透传）"""
import asyncio
from typing import List

import pytest

from app.application.agents.lifecycle.session import SessionLifecycleMixin


class _FakeSessionRepo:
    """只记录落库事件的会话仓库替身"""

    def __init__(self) -> None:
        self.events: List[object] = []

    async def add_event(self, session_id: str, event: object) -> None:
        self.events.append(event)


class _FakeUow:
    """最小工作单元：提供 session 仓库并支持异步上下文"""

    def __init__(self, repo: _FakeSessionRepo) -> None:
        self.session = repo

    async def __aenter__(self) -> "_FakeUow":
        return self

    async def __aexit__(self, *exc_info: object) -> bool:
        return False


def _host() -> tuple:
    repo = _FakeSessionRepo()
    host = object.__new__(SessionLifecycleMixin)
    host._uow_factory = lambda: _FakeUow(repo)
    return host, repo


def test_round_error_hint_renders_english(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FAILURE_CARD_ENABLED", "on")
    host, repo = _host()

    asyncio.run(host._persist_round_error(
        "s-1", "The task failed to start; please retry", language="en",
    ))

    event = repo.events[0]
    assert event.error == "The task failed to start; please retry"
    assert "Something went wrong" in event.hint


def test_round_error_hint_renders_chinese(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FAILURE_CARD_ENABLED", "on")
    host, repo = _host()

    asyncio.run(host._persist_round_error(
        "s-2", "任务启动失败，请重试", language="zh",
    ))

    event = repo.events[0]
    assert "系统处理时出现异常" in event.hint
