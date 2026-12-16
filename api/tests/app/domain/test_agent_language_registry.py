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

"""语言登记表扩展性：新增语种只加登记条目，不改链路"""
from __future__ import annotations

import pytest

from app.domain.agents.language import (
    LANGUAGE_PROFILES,
    LanguageProfile,
    build_language_block,
    check_reply_language,
    detect_message_language,
    normalize_language_code,
    resolve_working_language,
)

JAPANESE = LanguageProfile(
    code="ja",
    aliases=("ja", "ja-jp", "日本語", "japanese"),
    english_name="Japanese",
    native_name="日本語",
    scripts=("Hiragana", "Katakana", "Han"),
    distinctive_scripts=("Hiragana", "Katakana"),
    guard_kind="min_ratio",
    guard_threshold=0.3,
)

KOREAN = LanguageProfile(
    code="ko",
    aliases=("ko", "ko-kr", "한국어", "korean"),
    english_name="Korean",
    native_name="한국어",
    scripts=("Hangul", "Han"),
    distinctive_scripts=("Hangul",),
    guard_kind="min_ratio",
    guard_threshold=0.3,
)


@pytest.fixture()
def extended_registry(monkeypatch: pytest.MonkeyPatch) -> None:
    """临时登记日语与韩语，验证扩展无需改判定逻辑"""
    monkeypatch.setitem(LANGUAGE_PROFILES, "ja", JAPANESE)
    monkeypatch.setitem(LANGUAGE_PROFILES, "ko", KOREAN)


class TestRegistryExtension:
    """登记即生效"""

    def test_chinese_and_english_are_the_only_builtin_profiles(self) -> None:
        assert set(LANGUAGE_PROFILES) == {"zh", "en"}

    @pytest.mark.usefixtures("extended_registry")
    def test_detects_newly_registered_languages(self) -> None:
        assert detect_message_language("こんにちは、今日はいい天気ですね") == "ja"
        assert detect_message_language("안녕하세요, 반갑습니다") == "ko"

    @pytest.mark.usefixtures("extended_registry")
    def test_normalizes_new_aliases(self) -> None:
        assert normalize_language_code("ja-JP") == "ja"
        assert normalize_language_code("日本語") == "ja"
        assert normalize_language_code("ko-KR") == "ko"
        assert normalize_language_code("한국어") == "ko"

    @pytest.mark.usefixtures("extended_registry")
    def test_recognizes_explicit_instruction(self) -> None:
        assert resolve_working_language("日本語で回答してください", []) == "ja"
        assert resolve_working_language("한국어로 답변해 주세요", []) == "ko"

    @pytest.mark.usefixtures("extended_registry")
    def test_builds_language_block_from_profile(self) -> None:
        block = build_language_block("ja")
        assert "Working language: Japanese" in block
        assert "日本語" in block

    @pytest.mark.usefixtures("extended_registry")
    def test_checks_reply_language_with_profile_threshold(self) -> None:
        japanese_reply = "これは日本語のテストです。今日はいい天気ですね、よろしくお願いします。"
        assert check_reply_language("ja", japanese_reply) is True
        english_reply = "This is a long English reply that contains more than forty Latin letters in total."
        assert check_reply_language("ja", english_reply) is False

    @pytest.mark.usefixtures("extended_registry")
    def test_kanji_only_text_still_falls_back_to_chinese(self) -> None:
        """已知局限：纯汉字短句无法区分日语与中文"""
        assert detect_message_language("東京") == "zh"
