# -*- coding: utf-8 -*-
"""提示词包选择规则与回复语言开关默认值"""
from __future__ import annotations

import pytest

from app.core.features import is_reply_language_enabled, is_reply_language_guard_enabled
from app.domain.agents.prompts.registry.packs import FALLBACK_PACK, get_prompt_pack


@pytest.mark.parametrize("language", ["zh", "zh-CN", "zh_cn", "中文", "简体"])
def test_chinese_uses_chinese_pack(language: str) -> None:
    assert get_prompt_pack(language).language == "zh"


@pytest.mark.parametrize("language", ["en", "en-US", "English", "ja", "日本語", "auto", None])
def test_other_languages_use_fallback_pack(language: str | None) -> None:
    assert get_prompt_pack(language).language == FALLBACK_PACK


def test_reply_language_mode_defaults_to_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("REPLY_LANGUAGE_MODE", raising=False)
    assert is_reply_language_enabled() is True

    monkeypatch.setenv("REPLY_LANGUAGE_MODE", "off")
    assert is_reply_language_enabled() is False

    monkeypatch.setenv("REPLY_LANGUAGE_MODE", "bogus")
    assert is_reply_language_enabled() is True


def test_reply_language_guard_defaults_to_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("REPLY_LANGUAGE_GUARD_ENABLED", raising=False)
    assert is_reply_language_guard_enabled() is False

    monkeypatch.setenv("REPLY_LANGUAGE_GUARD_ENABLED", "on")
    assert is_reply_language_guard_enabled() is True
