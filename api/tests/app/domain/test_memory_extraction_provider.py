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

"""会话终局记忆提取改经运行期能力提供者的回归测试。"""
import asyncio
from types import SimpleNamespace

import pytest

import app.core.config as config_module
import app.domain.ports.runtime.providers as providers
from app.domain.sessions.lifecycle.session_lifecycle_guard import SessionLifecycleGuard


def _guard(planner_llm=object()) -> SessionLifecycleGuard:
    """构造仅携带记忆提取所需属性的守卫"""
    runner = SimpleNamespace(
        _uow_factory=object,
        _session_id="s1",
        _planner_llm=planner_llm,
        _agent_config=SimpleNamespace(memory_scope="shared", bot_id=""),
    )
    return SessionLifecycleGuard(runner)


def _enable_extraction(monkeypatch, enabled: bool) -> None:
    monkeypatch.setattr(
        config_module, "get_settings",
        lambda: SimpleNamespace(memory_extraction_enabled=enabled),
    )


@pytest.mark.asyncio
async def test_extraction_skipped_without_provider(monkeypatch) -> None:
    """组合根未注册提取器时不调度任何任务"""
    _enable_extraction(monkeypatch, True)
    monkeypatch.setattr(providers, "_providers", None)

    _guard().extract_memories()
    await asyncio.sleep(0)


@pytest.mark.asyncio
async def test_extraction_skipped_when_switch_off(monkeypatch) -> None:
    """开关关闭时不调用提取器"""
    _enable_extraction(monkeypatch, False)
    calls: list = []

    async def _extractor(*args):
        calls.append(args)

    monkeypatch.setattr(
        providers, "_providers",
        SimpleNamespace(extract_session_memories=_extractor),
    )

    _guard().extract_memories()
    await asyncio.sleep(0)

    assert calls == []


@pytest.mark.asyncio
async def test_extraction_invokes_registered_provider(monkeypatch) -> None:
    """开关开启且已注册时以正确参数 fire-and-forget 调用"""
    _enable_extraction(monkeypatch, True)
    calls: list = []

    async def _extractor(uow_factory, session_id, planner_llm, memory_scope, bot_id):
        calls.append((session_id, memory_scope, bot_id))

    monkeypatch.setattr(
        providers, "_providers",
        SimpleNamespace(extract_session_memories=_extractor),
    )

    _guard().extract_memories()
    await asyncio.sleep(0)

    assert calls == [("s1", "shared", "")]
