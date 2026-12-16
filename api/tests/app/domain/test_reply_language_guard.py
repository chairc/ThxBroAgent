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

"""最终交付语言纠偏：开关、调用次数与失败保留原文"""
from __future__ import annotations

from typing import Any

import pytest

from app.domain.agents.orchestration.react_agent import ReActAgent

_CHINESE_REPLY = "好的，我来帮你处理这个任务，请稍等片刻，完成后会通知你。"
_ENGLISH_REPLY = "This is the rewritten English reply for the final delivery."
_ENGLISH_FINAL = "This is a final English answer that is long enough to be checked."


def _make_agent(calls: list[list[dict[str, Any]]], outcome: Any) -> ReActAgent:
    agent = ReActAgent.__new__(ReActAgent)
    agent._prompt_language = None
    agent._system_prompt = ""

    async def fake_invoke_llm(messages: list[dict[str, Any]], **_: Any) -> dict[str, str]:
        calls.append(messages)
        if isinstance(outcome, Exception):
            raise outcome
        return {"content": outcome}

    agent._invoke_llm = fake_invoke_llm
    return agent


@pytest.mark.asyncio
async def test_guard_off_keeps_text_and_makes_no_llm_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("REPLY_LANGUAGE_GUARD_ENABLED", "off")
    calls: list[list[dict[str, Any]]] = []
    agent = _make_agent(calls, _ENGLISH_REPLY)

    result = await agent._guard_final_text(_CHINESE_REPLY, "en")

    assert result == _CHINESE_REPLY
    assert calls == []


@pytest.mark.asyncio
async def test_guard_on_rewrites_mismatched_text_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("REPLY_LANGUAGE_GUARD_ENABLED", "on")
    calls: list[list[dict[str, Any]]] = []
    agent = _make_agent(calls, _ENGLISH_REPLY)

    result = await agent._guard_final_text(_CHINESE_REPLY, "en")

    assert result == _ENGLISH_REPLY
    assert len(calls) == 1
    assert _CHINESE_REPLY in calls[0][0]["content"]


@pytest.mark.asyncio
async def test_guard_on_skips_matching_text(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REPLY_LANGUAGE_GUARD_ENABLED", "on")
    calls: list[list[dict[str, Any]]] = []
    agent = _make_agent(calls, _ENGLISH_REPLY)

    result = await agent._guard_final_text(_ENGLISH_FINAL, "en")

    assert result == _ENGLISH_FINAL
    assert calls == []


@pytest.mark.asyncio
async def test_guard_keeps_original_when_rewrite_still_mismatches(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("REPLY_LANGUAGE_GUARD_ENABLED", "on")
    calls: list[list[dict[str, Any]]] = []
    agent = _make_agent(calls, _CHINESE_REPLY)

    result = await agent._guard_final_text(_CHINESE_REPLY, "en")

    assert result == _CHINESE_REPLY
    assert len(calls) == 1


@pytest.mark.asyncio
async def test_guard_keeps_original_when_rewrite_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("REPLY_LANGUAGE_GUARD_ENABLED", "on")
    calls: list[list[dict[str, Any]]] = []
    agent = _make_agent(calls, RuntimeError("boom"))

    result = await agent._guard_final_text(_CHINESE_REPLY, "en")

    assert result == _CHINESE_REPLY
    assert len(calls) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("language", [None, "auto"])
async def test_guard_skips_unregistered_language(
    monkeypatch: pytest.MonkeyPatch, language: str | None
) -> None:
    monkeypatch.setenv("REPLY_LANGUAGE_GUARD_ENABLED", "on")
    calls: list[list[dict[str, Any]]] = []
    agent = _make_agent(calls, _ENGLISH_REPLY)

    result = await agent._guard_final_text(_CHINESE_REPLY, language)

    assert result == _CHINESE_REPLY
    assert calls == []
