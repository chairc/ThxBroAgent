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

"""OIDC 登录编排服务单元测试(state/PKCE/交换/映射/fail-closed)。"""
import json
from typing import Any, Optional

import pytest

from app.application.errors.exceptions import BadRequestError, ServiceUnavailableError
from app.application.identity.oidc.service import OidcLoginService
from app.core.config import Settings
from app.domain.identity.models.user import User, UserRole
from app.domain.identity.models.oidc import OidcUserClaims
from app.infrastructure.external.sso.oidc_client import OidcDiscovery, OidcTokenSet

_ISSUER = "https://idp.example.com/realms/main"
_REDIRECT_URI = "https://app.example.com/callback"


class FakeRedis:
    """最小 Redis 行为实现(支持 set/getdel/get/delete)"""

    def __init__(self) -> None:
        self.store: dict[str, str] = {}
        self.fail = False

    async def set(self, key: str, value: str, ex: Optional[int] = None) -> bool:
        if self.fail:
            raise RuntimeError("redis down")
        self.store[key] = value
        return True

    async def getdel(self, key: str) -> Optional[str]:
        if self.fail:
            raise RuntimeError("redis down")
        return self.store.pop(key, None)

    async def get(self, key: str) -> Optional[str]:
        return self.store.get(key)

    async def delete(self, key: str) -> None:
        self.store.pop(key, None)


class FakeRedisClient:
    def __init__(self, fake: FakeRedis) -> None:
        self.client = fake


class FakeOidcClient:
    def __init__(self) -> None:
        self.authorize_args: Optional[tuple] = None
        self.exchange_args: Optional[dict[str, Any]] = None
        self.claims: dict[str, Any] = {
            "sub": "user-1",
            "preferred_username": "alice",
            "name": "Alice",
            "phone_number": "13800000000",
            "email": "alice@example.com",
            "picture": "https://avatar",
        }
        self.exchange_error: Optional[Exception] = None
        self.verify_error: Optional[Exception] = None
        self.userinfo: dict[str, Any] = {}

    async def discover(self, issuer: Optional[str] = None) -> OidcDiscovery:
        return OidcDiscovery(
            issuer=_ISSUER,
            authorization_endpoint=f"{_ISSUER}/authorize",
            token_endpoint=f"{_ISSUER}/token",
            jwks_uri=f"{_ISSUER}/jwks",
            id_token_signing_alg_values_supported=("RS256",),
        )

    def build_authorize_url(self, discovery, redirect_uri, state, nonce, code_challenge) -> str:
        self.authorize_args = (redirect_uri, state, nonce, code_challenge)
        return f"{discovery.authorization_endpoint}?state={state}"

    def build_logout_url(self, discovery) -> str:
        return f"{discovery.authorization_endpoint}/logout?post_logout_redirect_uri="

    async def exchange_code(self, code, redirect_uri, code_verifier, issuer=None) -> OidcTokenSet:
        if self.exchange_error:
            raise self.exchange_error
        self.exchange_args = {
            "code": code,
            "redirect_uri": redirect_uri,
            "code_verifier": code_verifier,
            "issuer": issuer,
        }
        return OidcTokenSet(access_token="access-1", id_token="id-1")

    async def verify_id_token(self, id_token, nonce, issuer=None, discovery=None) -> dict[str, Any]:
        if self.verify_error:
            raise self.verify_error
        return dict(self.claims)

    async def fetch_userinfo(self, access_token, issuer=None) -> dict[str, Any]:
        return dict(self.userinfo)


class FakeUserService:
    def __init__(self) -> None:
        self.claims: Optional[OidcUserClaims] = None

    async def login_with_sso_user(self, claims: OidcUserClaims):
        self.claims = claims
        user = User(username=claims.username, role=UserRole.USER)
        return user, "access", "refresh"


def _settings() -> Settings:
    return Settings(
        env="development",
        oidc_issuer=_ISSUER,
        oidc_client_id="client-123",
        oidc_client_secret="secret-456",
        oidc_redirect_uri=_REDIRECT_URI,
    )


@pytest.mark.asyncio
async def test_build_login_config_persists_state_and_returns_urls():
    fake_redis = FakeRedis()
    oidc = FakeOidcClient()
    service = OidcLoginService(
        FakeUserService(), oidc_client=oidc,
        redis_client=FakeRedisClient(fake_redis), settings=_settings(),
    )

    authorize_url, callback, logout_url = await service.build_login_config()
    assert authorize_url.startswith(f"{_ISSUER}/authorize")
    assert callback == _REDIRECT_URI
    assert logout_url.endswith("post_logout_redirect_uri=")
    assert len(fake_redis.store) == 1

    payload = json.loads(next(iter(fake_redis.store.values())))
    assert payload["redirect_uri"] == _REDIRECT_URI
    assert payload["issuer"] == _ISSUER
    assert payload["nonce"] and payload["code_verifier"]


@pytest.mark.asyncio
async def test_complete_login_consumes_state_once_and_ignores_request_redirect():
    fake_redis = FakeRedis()
    fake_redis.store["oidc_login_state:state-1"] = json.dumps({
        "nonce": "nonce-1",
        "code_verifier": "verifier-1",
        "redirect_uri": _REDIRECT_URI,
        "issuer": _ISSUER,
    })
    oidc = FakeOidcClient()
    users = FakeUserService()
    service = OidcLoginService(
        users, oidc_client=oidc,
        redis_client=FakeRedisClient(fake_redis), settings=_settings(),
    )

    user, access, refresh = await service.complete_login("code-1", "state-1")
    assert (access, refresh) == ("access", "refresh")
    assert user.username == "alice"
    assert oidc.exchange_args["redirect_uri"] == _REDIRECT_URI
    assert oidc.exchange_args["code_verifier"] == "verifier-1"
    assert users.claims.sso_user_id == f"{_ISSUER}#user-1"
    assert users.claims.mobile == "13800000000"

    with pytest.raises(BadRequestError):
        await service.complete_login("code-1", "state-1")


@pytest.mark.asyncio
async def test_complete_login_requires_state():
    service = OidcLoginService(
        FakeUserService(), oidc_client=FakeOidcClient(),
        redis_client=FakeRedisClient(FakeRedis()), settings=_settings(),
    )
    with pytest.raises(BadRequestError):
        await service.complete_login("code-1", None)


@pytest.mark.asyncio
async def test_redis_failure_fails_closed():
    fake_redis = FakeRedis()
    fake_redis.fail = True
    service = OidcLoginService(
        FakeUserService(), oidc_client=FakeOidcClient(),
        redis_client=FakeRedisClient(fake_redis), settings=_settings(),
    )
    with pytest.raises(ServiceUnavailableError):
        await service.build_login_config()
    with pytest.raises(ServiceUnavailableError):
        await service.complete_login("code-1", "state-1")


@pytest.mark.asyncio
async def test_exchange_and_verify_errors_become_bad_request():
    fake_redis = FakeRedis()
    key = "oidc_login_state:state-1"
    fake_redis.store[key] = json.dumps({
        "nonce": "nonce-1", "code_verifier": "verifier-1",
        "redirect_uri": _REDIRECT_URI, "issuer": _ISSUER,
    })
    oidc = FakeOidcClient()
    oidc.exchange_error = ValueError("invalid_grant")
    service = OidcLoginService(
        FakeUserService(), oidc_client=oidc,
        redis_client=FakeRedisClient(fake_redis), settings=_settings(),
    )
    with pytest.raises(BadRequestError):
        await service.complete_login("code-1", "state-1")

    fake_redis.store[key] = json.dumps({
        "nonce": "nonce-1", "code_verifier": "verifier-1",
        "redirect_uri": _REDIRECT_URI, "issuer": _ISSUER,
    })
    oidc2 = FakeOidcClient()
    oidc2.verify_error = ValueError("bad signature")
    service2 = OidcLoginService(
        FakeUserService(), oidc_client=oidc2,
        redis_client=FakeRedisClient(fake_redis), settings=_settings(),
    )
    with pytest.raises(BadRequestError):
        await service2.complete_login("code-1", "state-1")
