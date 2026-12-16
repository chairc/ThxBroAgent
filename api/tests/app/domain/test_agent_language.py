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

"""工作语言判定：检测、继承、语言块与回复校验"""
from __future__ import annotations

import pytest

from app.domain.agents.language import (
    AUTO_LANGUAGE,
    DEFAULT_WORKING_LANGUAGE,
    LANGUAGE_PROFILES,
    build_language_block,
    check_reply_language,
    detect_message_language,
    normalize_language_code,
    resolve_working_language,
)


class TestNormalizeLanguageCode:
    """语言标记归一"""

    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            ("zh", "zh"),
            ("zh-CN", "zh"),
            ("zh_cn", "zh"),
            ("中文", "zh"),
            ("简体", "zh"),
            ("en", "en"),
            ("en-US", "en"),
            ("English", "en"),
            ("英文", "en"),
        ],
    )
    def test_known_aliases(self, raw: str, expected: str) -> None:
        assert normalize_language_code(raw) == expected

    @pytest.mark.parametrize("raw", ["", None, "ja", "日本語", "fr-FR"])
    def test_unknown_aliases(self, raw: str | None) -> None:
        assert normalize_language_code(raw) is None


class TestDetectMessageLanguage:
    """单条消息语言检测"""

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            ("Please summarize this report.", "en"),
            ("帮我把这份报告总结一下", "zh"),
            ("把 report.docx 翻译一下", "zh"),
            ("用英文回答：北京天气怎么样", "en"),
            ("用中文回答：what's the weather today", "zh"),
            ("请用英语回复我", "en"),
            ("Please reply in Chinese", "zh"),
            ("Answer in English, please.", "en"),
            ("東京", "zh"),
        ],
    )
    def test_detects_supported_languages(self, text: str, expected: str) -> None:
        assert detect_message_language(text) == expected

    @pytest.mark.parametrize(
        "text",
        [
            "こんにちは、今日はいい天気ですね",
            "안녕하세요, 반갑습니다",
            "สวัสดีครับ",
            "Привет, как дела?",
            "Hola, ¿cómo estás?",
            "Bonjour, comment ça va ?",
        ],
    )
    def test_unregistered_languages_become_auto(self, text: str) -> None:
        assert detect_message_language(text) == AUTO_LANGUAGE

    @pytest.mark.parametrize(
        "text",
        [
            "",
            "   ",
            "12345 !!!",
            "```python\nprint('中文')\n```",
            "`中文`",
            "https://example.com/中文文档",
            "好的，继续",
        ],
    )
    def test_returns_none_without_language_signal(self, text: str) -> None:
        assert detect_message_language(text) is None


class TestResolveWorkingLanguage:
    """工作语言继承链"""

    def test_current_message_wins(self) -> None:
        assert resolve_working_language("Please fix the bug", ["帮我看看"]) == "en"

    def test_history_is_used_when_current_has_no_signal(self) -> None:
        assert resolve_working_language("继续", ["请用英文回答"]) == "en"
        assert resolve_working_language("继续", ["帮我看下这个报错"]) == "zh"

    def test_latest_history_wins(self) -> None:
        assert resolve_working_language("继续", ["帮我看下", "Please continue in English"]) == "en"

    def test_default_when_no_signal(self) -> None:
        assert resolve_working_language("继续", []) == DEFAULT_WORKING_LANGUAGE
        assert resolve_working_language(None, None, default="zh") == "zh"

    def test_explicit_instruction_overrides_message_language(self) -> None:
        assert resolve_working_language("请用英文回答：这个方案可行吗？", ["帮我看下"]) == "en"


class TestBuildLanguageBlock:
    """语言块生成"""

    def test_chinese_block(self) -> None:
        block = build_language_block("zh")
        assert block.startswith("<working_language>")
        assert "中文" in block
        assert block.endswith("</working_language>")

    def test_english_block(self) -> None:
        block = build_language_block("en")
        assert "Working language: English" in block
        assert "plan step" in block

    def test_none_defaults_to_english(self) -> None:
        assert "Working language: English" in build_language_block(None)

    def test_auto_block(self) -> None:
        block = build_language_block(AUTO_LANGUAGE)
        assert "same language as the user's message" in block


class TestCheckReplyLanguage:
    """回复语言校验"""

    def test_english_reply_matches_english(self) -> None:
        assert check_reply_language("en", "Sure, I will handle this task right now.") is True

    def test_chinese_reply_does_not_match_english(self) -> None:
        text = "好的，我来帮你处理这个任务，请稍等片刻，完成后会通知你。"
        assert check_reply_language("en", text) is False

    def test_chinese_reply_matches_chinese(self) -> None:
        text = "好的，我来帮你处理这个任务，请稍等片刻，完成后会通知你，感谢耐心等待。"
        assert check_reply_language("zh", text) is True

    def test_english_reply_does_not_match_chinese(self) -> None:
        text = "This is a long English reply that contains more than forty Latin letters in total."
        assert check_reply_language("zh", text) is False

    @pytest.mark.parametrize("language", [None, AUTO_LANGUAGE, "ja"])
    def test_unregistered_language_is_not_checked(self, language: str | None) -> None:
        assert check_reply_language(language, "随便一段中文回复内容，用来验证跳过校验的逻辑。") is True


def test_registry_only_contains_chinese_and_english() -> None:
    """本轮只登记中英，新增语言按 spec §11 追加"""
    assert set(LANGUAGE_PROFILES) == {"zh", "en"}
