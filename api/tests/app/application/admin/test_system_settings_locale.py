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

"""系统设置公开契约中的语言字段测试(默认语言 + i18n 开关)。"""
import pytest

from app.application.admin.settings.service import SystemSettingsService
from app.application.errors.exceptions import BadRequestError
from app.core.system_settings import set_overrides


@pytest.fixture(autouse=True)
def _reset_overrides():
    """每个用例独占覆盖层快照, 避免进程内状态互相污染"""
    set_overrides({})
    yield
    set_overrides({})


def _service() -> SystemSettingsService:
    """公开视图不依赖 UoW, 传空工厂即可"""
    return SystemSettingsService(lambda: None)


@pytest.mark.asyncio
async def test_public_settings_locale_defaults(monkeypatch):
    """未配置且开关缺省: 默认语言 en-US / i18n_enabled=True"""
    monkeypatch.delenv("I18N_MODE", raising=False)

    data = await _service().get_public_settings()

    assert data["default_locale"] == "en-US"
    assert data["i18n_enabled"] is True


@pytest.mark.asyncio
async def test_public_settings_reflects_disabled_switch(monkeypatch):
    """显式关闭开关: i18n_enabled 同步为 False"""
    monkeypatch.setenv("I18N_MODE", "off")

    data = await _service().get_public_settings()

    assert data["i18n_enabled"] is False


@pytest.mark.asyncio
async def test_public_settings_reflects_override_and_switch(monkeypatch):
    """覆盖默认语言为 zh-CN 且开关开启: 两个字段同步生效"""
    monkeypatch.setenv("I18N_MODE", "on")
    set_overrides({"default_locale": "zh-CN"})

    data = await _service().get_public_settings()

    assert data["default_locale"] == "zh-CN"
    assert data["i18n_enabled"] is True


@pytest.mark.asyncio
async def test_public_settings_ignores_unsupported_override(monkeypatch):
    """脏配置(不支持的语言)回退出厂默认值"""
    monkeypatch.setenv("I18N_MODE", "on")
    set_overrides({"default_locale": "fr-FR"})

    data = await _service().get_public_settings()

    assert data["default_locale"] == "en-US"


def test_validate_default_locale():
    """写入校验: 仅接受受支持语言"""
    service = _service()

    assert service._validate({"default_locale": "zh-CN"}) == ({"default_locale": "zh-CN"}, [])

    with pytest.raises(BadRequestError):
        service._validate({"default_locale": "fr-FR"})
