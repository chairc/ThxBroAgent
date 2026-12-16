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

"""统一异常出口的国际化测试（关闭态 legacy 中文 / 开启态按请求语言）"""
import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.application.errors.exceptions import BadRequestError
from app.core.i18n import localized
from app.domain.errors import NotFoundError
from app.interfaces.errors.exception_handlers import register_exception_handlers


def _client() -> TestClient:
    """构造仅注册统一异常出口的最小应用"""
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/static")
    async def _static():
        raise NotFoundError("Session not found")

    @app.get("/dynamic")
    async def _dynamic():
        raise BadRequestError(localized("User [{user_id}] not found", user_id="u-1"))

    @app.get("/http")
    async def _http():
        raise HTTPException(status_code=418, detail="Version not found")

    @app.get("/boom")
    async def _boom():
        raise RuntimeError("boom")

    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture
def i18n_off(monkeypatch):
    """开关显式关闭态"""
    monkeypatch.setenv("I18N_MODE", "off")


@pytest.fixture
def i18n_on(monkeypatch):
    monkeypatch.setenv("I18N_MODE", "on")


def test_disabled_returns_legacy_chinese(i18n_off):
    resp = _client().get("/static")
    assert resp.status_code == 404
    assert resp.json() == {"code": 404, "msg": "会话不存在", "data": {}}


def test_disabled_ignores_request_locale(i18n_off):
    resp = _client().get("/static", headers={"X-Locale": "en-US"})
    assert resp.json()["msg"] == "会话不存在"


def test_enabled_by_default(monkeypatch):
    """未设置 I18N_MODE 时按请求语言返回(缺省开启)"""
    monkeypatch.delenv("I18N_MODE", raising=False)
    resp = _client().get("/static", headers={"X-Locale": "en-US"})
    assert resp.json() == {"code": 404, "msg": "Session not found", "data": {}}


def test_enabled_returns_source_english(i18n_on):
    resp = _client().get("/static", headers={"X-Locale": "en-US"})
    assert resp.status_code == 404
    assert resp.json() == {"code": 404, "msg": "Session not found", "data": {}}


def test_enabled_returns_chinese_by_x_locale(i18n_on):
    resp = _client().get("/static", headers={"X-Locale": "zh-CN"})
    assert resp.json()["msg"] == "会话不存在"


def test_enabled_returns_chinese_by_accept_language(i18n_on):
    resp = _client().get("/static", headers={"Accept-Language": "zh-CN,zh;q=0.9"})
    assert resp.json()["msg"] == "会话不存在"


def test_dynamic_message_keeps_code_and_data(i18n_on):
    en = _client().get("/dynamic", headers={"X-Locale": "en-US"}).json()
    zh = _client().get("/dynamic", headers={"X-Locale": "zh-CN"}).json()
    assert en == {"code": 400, "msg": "User [u-1] not found", "data": {}}
    assert zh == {"code": 400, "msg": "用户[u-1]不存在", "data": {}}


def test_http_exception_is_localized(i18n_on):
    en = _client().get("/http", headers={"X-Locale": "en-US"}).json()
    zh = _client().get("/http", headers={"X-Locale": "zh-CN"}).json()
    assert en["code"] == 418
    assert en["msg"] == "Version not found"
    assert zh["msg"] == "版本不存在"


def test_unhandled_exception_returns_localized_fallback(i18n_off):
    resp = _client().get("/boom")
    assert resp.status_code == 500
    assert resp.json() == {"code": 500, "msg": "服务器出现异常请稍后重试", "data": {}}


def test_unhandled_exception_fallback_english_when_enabled(i18n_on):
    resp = _client().get("/boom", headers={"X-Locale": "en-US"})
    assert resp.json()["msg"] == "Server error, please try again later"
