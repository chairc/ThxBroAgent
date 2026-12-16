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

"""语言解析单元测试（归一化/请求头优先级/q 权重/关闭态）"""
import pytest

from app.core.features import is_i18n_enabled
from app.core.i18n.locale import (
    DEFAULT_LOCALE,
    LEGACY_LOCALE,
    negotiate_locale,
    normalize_locale,
    resolve_request_locale,
)


@pytest.fixture
def i18n_off(monkeypatch):
    """开关显式关闭态"""
    monkeypatch.setenv("I18N_MODE", "off")


@pytest.fixture
def i18n_on(monkeypatch):
    """开关开启态"""
    monkeypatch.setenv("I18N_MODE", "on")


def test_normalize_locale_maps_supported_tags():
    assert normalize_locale("zh-CN") == "zh-CN"
    assert normalize_locale("zh_CN") == "zh-CN"
    assert normalize_locale(" zh-cn ") == "zh-CN"
    assert normalize_locale("en-US") == "en-US"
    assert normalize_locale("en") == "en-US"
    assert normalize_locale("en-GB") == "en-US"
    assert normalize_locale("zh-TW") == "zh-CN"


def test_normalize_locale_rejects_unknown():
    assert normalize_locale(None) is None
    assert normalize_locale("") is None
    assert normalize_locale("   ") is None
    assert normalize_locale("fr-FR") is None


def test_x_locale_has_highest_priority():
    assert negotiate_locale("zh-CN", "en-US") == "zh-CN"
    assert negotiate_locale("en-US", "zh-CN") == "en-US"


def test_invalid_x_locale_falls_back_to_accept_language():
    assert negotiate_locale("fr-FR", "en-US,en;q=0.9") == "en-US"
    assert negotiate_locale("", "zh-CN") == "zh-CN"


def test_accept_language_respects_q_weight():
    assert negotiate_locale(None, "en;q=0.3, zh-CN;q=0.9") == "zh-CN"
    assert negotiate_locale(None, "zh-CN;q=0.2, en-US;q=0.8") == "en-US"


def test_accept_language_keeps_original_order_on_equal_weight():
    assert negotiate_locale(None, "zh-CN;q=0.5, en-US;q=0.5") == "zh-CN"


def test_accept_language_ignores_wildcard_and_unknown():
    assert negotiate_locale(None, "*,fr-FR;q=0.9") == DEFAULT_LOCALE


def test_accept_language_malformed_weight_falls_back_to_default_weight():
    assert negotiate_locale(None, "zh-CN;q=abc, en-US;q=0.1") == "zh-CN"


def test_negotiate_locale_without_headers_returns_default():
    assert negotiate_locale(None, None) == DEFAULT_LOCALE


def test_i18n_enabled_by_default(monkeypatch):
    monkeypatch.delenv("I18N_MODE", raising=False)
    assert is_i18n_enabled() is True


def test_i18n_enabled_accepts_on_values(monkeypatch):
    for value in ("on", "true", "1", "yes", " ON "):
        monkeypatch.setenv("I18N_MODE", value)
        assert is_i18n_enabled() is True


def test_i18n_explicit_off_disables(monkeypatch):
    for value in ("off", "false", "0", "no"):
        monkeypatch.setenv("I18N_MODE", value)
        assert is_i18n_enabled() is False


def test_i18n_invalid_value_warns_and_stays_enabled(monkeypatch, caplog):
    monkeypatch.setenv("I18N_MODE", "enabled")
    assert is_i18n_enabled() is True
    assert "I18N_MODE" in caplog.text


def test_resolve_locale_forces_legacy_when_disabled(i18n_off):
    assert resolve_request_locale("en-US", "en-US") == LEGACY_LOCALE
    assert resolve_request_locale(None, None) == LEGACY_LOCALE


def test_resolve_locale_negotiates_when_enabled(i18n_on):
    assert resolve_request_locale("zh-CN", "en-US") == "zh-CN"
    assert resolve_request_locale(None, "zh-CN,zh;q=0.9") == "zh-CN"


def test_resolve_locale_defaults_to_source_when_enabled(i18n_on):
    assert resolve_request_locale(None, None) == DEFAULT_LOCALE
    assert DEFAULT_LOCALE == "en-US"
