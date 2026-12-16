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

"""助理风格人设领域模型与风格块单元测试。"""
import re
from datetime import datetime

from app.domain.agents.personality import build_style_block, with_style_block
from app.domain.identity.models.assistant_style import (
    PERSONA_TEXT_MAX,
    AssistantPersonaPreset,
    AssistantStyle,
    AssistantTone,
    is_blank_style,
    normalize_assistant_style,
    sanitize_persona_text,
)

_CJK = re.compile(r"[\u4e00-\u9fff]")


def test_normalize_empty_and_unknown_values_fall_back_to_default():
    style = normalize_assistant_style(None)
    assert style.tone is AssistantTone.DEFAULT
    assert style.persona_preset is AssistantPersonaPreset.NONE
    assert style.persona_text == ""

    broken = normalize_assistant_style({"tone": "shouty", "persona_preset": "pirate"})
    assert broken.tone is AssistantTone.DEFAULT
    assert broken.persona_preset is AssistantPersonaPreset.NONE


def test_normalize_drops_persona_text_for_preset_other_than_custom():
    style = normalize_assistant_style({
        "tone": "concise",
        "persona_preset": "engineer",
        "persona_text": "should be ignored",
    })
    assert style.tone is AssistantTone.CONCISE
    assert style.persona_preset is AssistantPersonaPreset.ENGINEER
    assert style.persona_text == ""


def test_normalize_keeps_custom_text_but_strips_control_chars_and_truncates():
    style = normalize_assistant_style({
        "persona_preset": "custom",
        "persona_text": "  你好\x00 ThxBro  " + "a" * (PERSONA_TEXT_MAX + 20),
    })
    assert style.persona_preset is AssistantPersonaPreset.CUSTOM
    assert style.persona_text.startswith("你好 ThxBro")
    assert len(style.persona_text) == PERSONA_TEXT_MAX


def test_normalize_parses_updated_at_and_ignores_broken_values():
    parsed = normalize_assistant_style({"updated_at": "2026-12-10T10:00:00"})
    assert parsed.updated_at == datetime(2026, 12, 10, 10, 0, 0)
    assert normalize_assistant_style({"updated_at": "not-a-date"}).updated_at is None
    assert normalize_assistant_style({"updated_at": 42}).updated_at is None


def test_sanitize_persona_text_handles_non_string_input():
    assert sanitize_persona_text(None) == ""
    assert sanitize_persona_text(123) == ""
    assert sanitize_persona_text("  hi\tthere ") == "hithere"


def test_is_blank_style_covers_default_and_empty_custom():
    assert is_blank_style(None) is True
    assert is_blank_style(AssistantStyle()) is True
    assert is_blank_style(AssistantStyle(persona_preset=AssistantPersonaPreset.CUSTOM)) is True
    assert is_blank_style(AssistantStyle(tone=AssistantTone.CONCISE)) is False
    assert is_blank_style(
        AssistantStyle(persona_preset=AssistantPersonaPreset.ENGINEER)
    ) is False
    assert is_blank_style(
        AssistantStyle(
            persona_preset=AssistantPersonaPreset.CUSTOM,
            persona_text="更像一位编辑",
        )
    ) is False


def test_build_style_block_returns_empty_for_default_settings():
    assert build_style_block(None, "zh") == ""
    assert build_style_block(AssistantStyle(), "zh") == ""
    assert build_style_block(AssistantStyle(), "en") == ""


def test_build_style_block_injects_tone_and_priority_notice_in_chinese():
    block = build_style_block(AssistantStyle(tone=AssistantTone.CONCISE), "zh")
    assert block.startswith("<thxbro_style>")
    assert block.endswith("</thxbro_style>")
    assert "简洁" in block
    assert "优先级" in block
    assert "语气要求" in block


def test_build_style_block_uses_english_copy_for_english_language():
    block = build_style_block(AssistantStyle(tone=AssistantTone.PROFESSIONAL), "en")
    assert "Professional" in block
    assert "Priority:" in block
    assert not _CJK.search(block)


def test_build_style_block_injects_preset_persona_without_tone_instruction():
    zh_block = build_style_block(
        AssistantStyle(persona_preset=AssistantPersonaPreset.TEACHER), "zh"
    )
    assert "耐心老师" in zh_block
    assert "拆成小步" in zh_block
    assert "语气要求" not in zh_block

    en_block = build_style_block(
        AssistantStyle(persona_preset=AssistantPersonaPreset.TEACHER), "en"
    )
    assert "Patient teacher" in en_block
    assert not _CJK.search(en_block)


def test_build_style_block_keeps_custom_persona_verbatim_in_both_languages():
    style = AssistantStyle(
        persona_preset=AssistantPersonaPreset.CUSTOM,
        persona_text="说话像一位冷静的编辑",
    )
    assert "说话像一位冷静的编辑" in build_style_block(style, "zh")
    assert "说话像一位冷静的编辑" in build_style_block(style, "en")


def test_off_mode_language_none_falls_back_to_chinese_block():
    block = build_style_block(AssistantStyle(tone=AssistantTone.WARM), None)
    assert "温暖" in block
    assert _CJK.search(block) is not None


def test_with_style_block_keeps_text_when_block_is_empty():
    assert with_style_block("hello", "") == "hello"
    assert with_style_block("hello", None) == "hello"
    assert with_style_block("hello", "<thxbro_style/>") == "<thxbro_style/>\n\nhello"
