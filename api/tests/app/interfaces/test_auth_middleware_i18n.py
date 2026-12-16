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

"""认证中间件 401 文案的国际化测试（关闭态 legacy 中文 / 开启态按请求语言）"""
import logging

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


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/api/auth/registration-methods"),
        ("post", "/api/auth/registration/challenges"),
        ("post", "/api/auth/register"),
        ("post", "/api/auth/email-login"),
    ],
)
def test_anonymous_registration_paths_bypass_auth(i18n_off, method, path):
    """注册渠道查询、验证码申请、建号与邮箱登录在未登录时不得被中间件 401 拦截"""
    resp = getattr(_client(), method)(path)
    assert resp.status_code == 404


class _FakeUserRepository:
    def __init__(self, user):
        self.user = user

    async def get_by_id(self, user_id):
        return self.user if self.user and self.user.id == user_id else None


class _FakeUow:
    def __init__(self, user):
        self.user = _FakeUserRepository(user)

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False


class _BrokenBlacklist:
    """模拟 Redis 运行期断连的黑名单"""

    async def is_blacklisted(self, _token):
        raise ConnectionError("redis down")


async def _not_blacklisted(_token: str) -> bool:
    """令牌未登出"""
    return False


def _authorized_client(monkeypatch, user) -> TestClient:
    """构造带认证中间件、伪造用户状态的客户端"""
    from app.interfaces.middleware import auth as auth_module

    monkeypatch.setattr(auth_module, "get_uow", lambda: _FakeUow(user))
    monkeypatch.setattr(auth_module, "is_token_blacklisted", _not_blacklisted)
    return _client()


def test_active_user_token_passes(monkeypatch, i18n_off):
    from app.core.security import create_access_token
    from app.domain.identity.models.user import User

    user = User(username="alice")
    token = create_access_token({"sub": user.id, "ver": 0})
    response = _authorized_client(monkeypatch, user).get(
        "/api/protected", headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200


def test_frozen_user_token_is_rejected(monkeypatch, i18n_off):
    from app.core.security import create_access_token
    from app.domain.identity.models.user import User

    user = User(username="alice", is_active=False)
    token = create_access_token({"sub": user.id, "ver": 0})
    response = _authorized_client(monkeypatch, user).get(
        "/api/protected", headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 401
    assert "令牌已失效" in response.json()["msg"]


def test_stale_auth_version_token_is_rejected(monkeypatch, i18n_off):
    from app.core.security import create_access_token
    from app.domain.identity.models.user import User

    user = User(username="alice", auth_version=1)
    token = create_access_token({"sub": user.id, "ver": 0})
    response = _authorized_client(monkeypatch, user).get(
        "/api/protected", headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 401


def test_redis_blacklist_runtime_failure_fails_open(monkeypatch, i18n_off, caplog):
    """Redis 运行期断连时黑名单校验降级，不阻断已认证请求"""
    from app.core import security
    from app.core.security import create_access_token
    from app.domain.identity.models.user import User
    from app.interfaces.middleware import auth as auth_module

    security._blacklist_failure_logged = False
    monkeypatch.setattr(
        security, "_get_token_blacklist", lambda: _BrokenBlacklist(),
    )
    user = User(username="alice")
    token = create_access_token({"sub": user.id, "ver": 0})
    monkeypatch.setattr(auth_module, "get_uow", lambda: _FakeUow(user))

    with caplog.at_level(logging.WARNING, logger="app.core.security"):
        response = _client().get(
            "/api/protected", headers={"Authorization": f"Bearer {token}"},
        )

    assert response.status_code == 200
    assert "skipping check" in caplog.text
    security._blacklist_failure_logged = False
