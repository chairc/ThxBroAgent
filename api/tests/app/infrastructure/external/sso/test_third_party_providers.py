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

"""第三方平台适配器单元测试（mock HTTP 传输）。"""
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from app.domain.identity.models.third_party import (
    SUBJECT_TYPE_OPENID,
    SUBJECT_TYPE_PROVIDER,
    SUBJECT_TYPE_UNIONID,
    IdentityProvider,
)
from app.infrastructure.external.sso.providers.base import OAuthHttpError
from app.infrastructure.external.sso.providers.github import GitHubAuthProvider
from app.infrastructure.external.sso.providers.registry import get_third_party_provider
from app.infrastructure.external.sso.providers.wechat import WeChatAuthProvider


def _provider(code: str = "github") -> IdentityProvider:
    return IdentityProvider(
        code=code, display_name=code, client_id="cid", client_secret="secret",
    )


def _client(handler) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def test_github_authorize_url_contains_required_params():
    adapter = GitHubAuthProvider()
    url = adapter.build_authorize_url(_provider(), "http://app/callback", "state-1")
    parsed = urlparse(url)
    query = parse_qs(parsed.query)

    assert parsed.netloc == "github.com"
    assert query["client_id"] == ["cid"]
    assert query["state"] == ["state-1"]
    assert query["redirect_uri"] == ["http://app/callback"]
    assert "read:user" in query["scope"][0]


@pytest.mark.asyncio
async def test_github_exchange_and_profile_with_primary_verified_email():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/login/oauth/access_token":
            return httpx.Response(200, json={"access_token": "gh-token"})
        if request.url.path == "/user":
            return httpx.Response(200, json={"id": 42, "login": "alice", "avatar_url": "https://a"})
        if request.url.path == "/user/emails":
            return httpx.Response(200, json=[
                {"email": "secondary@example.com", "primary": False, "verified": True},
                {"email": "primary@example.com", "primary": True, "verified": True},
            ])
        return httpx.Response(404)

    adapter = GitHubAuthProvider(http_client=_client(handler))
    token = await adapter.exchange_code(_provider(), "code", "http://app/callback")
    profile = await adapter.fetch_profile(_provider(), token)

    assert profile.subject == "42"
    assert profile.subject_type == SUBJECT_TYPE_PROVIDER
    assert profile.username == "alice"
    assert profile.email == "primary@example.com"


@pytest.mark.asyncio
async def test_github_exchange_failure_is_normalized():
    adapter = GitHubAuthProvider(
        http_client=_client(lambda request: httpx.Response(200, json={"error": "bad_verification_code"})),
    )
    with pytest.raises(ValueError):
        await adapter.exchange_code(_provider(), "code", "http://app/callback")


@pytest.mark.asyncio
async def test_github_probe_accepts_authorize_redirect():
    adapter = GitHubAuthProvider(
        http_client=_client(lambda request: httpx.Response(
            302, headers={"Location": "https://github.com/login"},
        )),
    )

    latency = await adapter.probe(_provider())

    assert latency >= 0


@pytest.mark.asyncio
async def test_redirect_is_rejected():
    adapter = GitHubAuthProvider(
        http_client=_client(lambda request: httpx.Response(302, headers={"Location": "https://evil"})),
    )
    with pytest.raises(OAuthHttpError):
        await adapter.fetch_profile(_provider(), _token())


def _token():
    from app.domain.identity.models.third_party import OAuthTokenResult
    return OAuthTokenResult(access_token="gh-token")


def test_wechat_authorize_url_uses_qrconnect_and_state():
    adapter = WeChatAuthProvider()
    url = adapter.build_authorize_url(_provider("wechat"), "http://app/callback", "state-2")
    parsed = urlparse(url)
    query = parse_qs(parsed.query)

    assert parsed.netloc == "open.weixin.qq.com"
    assert parsed.path == "/connect/qrconnect"
    assert query["appid"] == ["cid"]
    assert query["scope"] == ["snsapi_login"]
    assert url.endswith("#wechat_redirect")


@pytest.mark.asyncio
async def test_wechat_profile_prefers_unionid():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/sns/oauth2/access_token":
            return httpx.Response(200, json={"access_token": "wx-token", "openid": "openid-1"})
        if request.url.path == "/sns/userinfo":
            return httpx.Response(200, json={
                "openid": "openid-1", "unionid": "unionid-1",
                "nickname": "小明", "headimgurl": "https://a",
            })
        return httpx.Response(404)

    adapter = WeChatAuthProvider(http_client=_client(handler))
    token = await adapter.exchange_code(_provider("wechat"), "code", "http://app/callback")
    profile = await adapter.fetch_profile(_provider("wechat"), token)

    assert profile.subject == "unionid-1"
    assert profile.subject_type == SUBJECT_TYPE_UNIONID
    assert profile.raw_profile["openid"] == "openid-1"


@pytest.mark.asyncio
async def test_wechat_profile_falls_back_to_openid():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/sns/oauth2/access_token":
            return httpx.Response(200, json={"access_token": "wx-token", "openid": "openid-1"})
        if request.url.path == "/sns/userinfo":
            return httpx.Response(200, json={"openid": "openid-1", "nickname": "小明"})
        return httpx.Response(404)

    adapter = WeChatAuthProvider(http_client=_client(handler))
    token = await adapter.exchange_code(_provider("wechat"), "code", "http://app/callback")
    profile = await adapter.fetch_profile(_provider("wechat"), token)

    assert profile.subject == "openid-1"
    assert profile.subject_type == SUBJECT_TYPE_OPENID


@pytest.mark.asyncio
async def test_wechat_error_code_is_normalized():
    adapter = WeChatAuthProvider(
        http_client=_client(lambda request: httpx.Response(200, json={"errcode": 40029, "errmsg": "invalid code"})),
    )
    with pytest.raises(ValueError):
        await adapter.exchange_code(_provider("wechat"), "code", "http://app/callback")


def test_registry_resolves_known_codes_only():
    assert get_third_party_provider("github").code == "github"
    assert get_third_party_provider("wechat").code == "wechat"
    assert get_third_party_provider("unknown") is None
