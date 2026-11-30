#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""认证中间件 401 文案的国际化测试（关闭态 legacy 中文 / 开启态按请求语言）"""
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.interfaces.middleware.auth import AuthMiddleware


def _client() -> TestClient:
    """构造带认证中间件的最小应用"""
    app = FastAPI()
    app.add_middleware(AuthMiddleware)

    @app.get("/api/protected")
    async def _protected():
        return {"ok": True}

    return TestClient(app)


@pytest.fixture
def i18n_off(monkeypatch):
    """开关显式关闭态"""
    monkeypatch.setenv("I18N_MODE", "off")


@pytest.fixture
def i18n_on(monkeypatch):
    monkeypatch.setenv("I18N_MODE", "on")


def test_missing_token_legacy_chinese(i18n_off):
    resp = _client().get("/api/protected")
    assert resp.status_code == 401
    assert resp.json() == {"code": 401, "msg": "未提供认证令牌", "data": None}


def test_missing_token_english_by_default(monkeypatch):
    """未设置 I18N_MODE 时按请求语言返回(缺省开启)"""
    monkeypatch.delenv("I18N_MODE", raising=False)
    resp = _client().get("/api/protected", headers={"X-Locale": "en-US"})
    assert resp.json()["msg"] == "Authentication token not provided"


def test_missing_token_english_when_enabled(i18n_on):
    resp = _client().get("/api/protected", headers={"X-Locale": "en-US"})
    assert resp.json()["msg"] == "Authentication token not provided"


def test_missing_token_chinese_when_enabled(i18n_on):
    resp = _client().get("/api/protected", headers={"X-Locale": "zh-CN"})
    assert resp.json()["msg"] == "未提供认证令牌"


def test_invalid_token_legacy_chinese(i18n_off):
    resp = _client().get("/api/protected", headers={"Authorization": "Bearer not-a-token"})
    assert resp.status_code == 401
    assert resp.json()["msg"] == "认证令牌无效或已过期"


def test_invalid_token_english_when_enabled(i18n_on):
    resp = _client().get(
        "/api/protected",
        headers={"Authorization": "Bearer not-a-token", "X-Locale": "en-US"},
    )
    assert resp.json()["msg"] == "Invalid or expired authentication token"


def test_public_path_bypasses_auth(i18n_off):
    resp = _client().get("/api/app-config/ui")
    assert resp.status_code == 404
