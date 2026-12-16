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

"""反问候选答案列表测试。

覆盖开关默认值、工具 schema 暴露差异、候选规范化与事件字段。
"""
import pytest

from app.core.features import is_ask_user_options_enabled
from app.domain.agents.orchestration.react_agent import (
    _MAX_ASK_OPTIONS,
    _build_ask_message,
    _normalize_ask_options,
)
from app.domain.agents.tools.message import MessageTool


def _ask_user_schema(tool: MessageTool, language: str | None = None) -> dict:
    """取 message_ask_user 的 schema"""
    tools = tool.get_tools(language)
    return next(t for t in tools if t["function"]["name"] == "message_ask_user")


def test_flag_defaults_off(monkeypatch):
    monkeypatch.delenv("ASK_USER_OPTIONS_ENABLED", raising=False)

    assert is_ask_user_options_enabled() is False


@pytest.mark.parametrize("raw", ["on", "true", "1", "yes"])
def test_flag_enabled_values(monkeypatch, raw):
    monkeypatch.setenv("ASK_USER_OPTIONS_ENABLED", raw)

    assert is_ask_user_options_enabled() is True


def test_schema_hides_options_when_disabled(monkeypatch):
    monkeypatch.delenv("ASK_USER_OPTIONS_ENABLED", raising=False)
    tool = MessageTool()

    for language in (None, "zh", "en"):
        properties = _ask_user_schema(tool, language)["function"]["parameters"]["properties"]
        assert "options" not in properties


def test_schema_exposes_options_when_enabled(monkeypatch):
    monkeypatch.setenv("ASK_USER_OPTIONS_ENABLED", "on")
    tool = MessageTool()

    for language in (None, "zh", "en"):
        properties = _ask_user_schema(tool, language)["function"]["parameters"]["properties"]
        assert properties["options"]["type"] == "array"
        if language == "en":
            assert "(Optional)" in properties["options"]["description"]


def test_normalize_accepts_single_string():
    assert _normalize_ask_options("  图表  ") == ["图表"]


def test_normalize_dedupes_and_limits():
    raw = ["A", " A ", "", "B", None, 3] + [f"opt-{i}" for i in range(10)]

    options = _normalize_ask_options(raw)

    assert options[:3] == ["A", "B", "opt-0"]
    assert len(options) == _MAX_ASK_OPTIONS


def test_normalize_ignores_invalid_payload():
    assert _normalize_ask_options(None) == []
    assert _normalize_ask_options({"a": 1}) == []
    assert _normalize_ask_options([1, 2, 3]) == []


def test_build_ask_message_disabled_has_no_options(monkeypatch):
    monkeypatch.delenv("ASK_USER_OPTIONS_ENABLED", raising=False)

    event = _build_ask_message("选哪个?", ["A", "B"])

    assert event.is_ask is True
    assert event.ask_options == []


def test_build_ask_message_enabled_carries_options(monkeypatch):
    monkeypatch.setenv("ASK_USER_OPTIONS_ENABLED", "on")

    event = _build_ask_message("选哪个?", ["A", " A ", "B"])

    assert event.ask_options == ["A", "B"]
