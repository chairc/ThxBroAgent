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

"""OIDC 客户端单元测试(发现/JWKS/令牌交换/验签/client_credentials)。"""
import base64
import json
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs

import httpx
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from jose import jwt

from app.core.config import Settings
from app.infrastructure.external.sso.oidc_client import OidcClient

_ISSUER = "https://idp.example.com/realms/main"
_CLIENT_ID = "client-123"
_CLIENT_SECRET = "secret-456"
_REDIRECT_URI = "https://app.example.com/callback"


def _b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _b64u_int(value: int) -> str:
    return _b64u(value.to_bytes((value.bit_length() + 7) // 8, "big"))


def _make_key(kid: str):
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    numbers = private_key.public_key().public_numbers()
    jwk_dict = {
        "kty": "RSA",
        "kid": kid,
        "use": "sig",
        "alg": "RS256",
        "n": _b64u_int(numbers.n),
        "e": _b64u_int(numbers.e),
    }
    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("utf-8")
    return private_pem, jwk_dict


def _id_token(private_pem: str, kid: str, nonce: str, **overrides) -> str:
    now = datetime.now(timezone.utc)
    claims = {
        "iss": _ISSUER,
        "aud": _CLIENT_ID,
        "sub": "user-1",
        "nonce": nonce,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=5)).timestamp()),
    }
    claims.update(overrides)
    return jwt.encode(claims, private_pem, algorithm="RS256", headers={"kid": kid})


def _settings() -> Settings:
    return Settings(
        env="development",
        oidc_issuer=_ISSUER,
        oidc_client_id=_CLIENT_ID,
        oidc_client_secret=_CLIENT_SECRET,
        oidc_redirect_uri=_REDIRECT_URI,
        oidc_clock_skew_seconds=30,
    )


def _transport(state: dict) -> httpx.MockTransport:
    discovery = {
        "issuer": _ISSUER,
        "authorization_endpoint": f"{_ISSUER}/authorize",
        "token_endpoint": f"{_ISSUER}/token",
        "userinfo_endpoint": f"{_ISSUER}/userinfo",
        "jwks_uri": f"{_ISSUER}/jwks",
        "end_session_endpoint": f"{_ISSUER}/logout",
        "id_token_signing_alg_values_supported": ["RS256"],
    }

    async def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        state.setdefault("requests", []).append(request)
        if path.endswith("/.well-known/openid-configuration"):
            state["discovery_calls"] = state.get("discovery_calls", 0) + 1
            return httpx.Response(200, json=discovery)
        if path.endswith("/jwks"):
            state["jwks_calls"] = state.get("jwks_calls", 0) + 1
            key = state.get("jwks_key") or state["key1"]
            if state.get("jwks_rotate") and state["jwks_calls"] > 1:
                key = state["key2"]
            return httpx.Response(200, json={"keys": [key]})
        if path.endswith("/token"):
            body = parse_qs(request.content.decode())
            state["last_token_body"] = body
            state["last_token_headers"] = dict(request.headers)
            return httpx.Response(200, json={
                "access_token": "access-1",
                "token_type": "Bearer",
                "expires_in": 3600,
                "id_token": state.get("id_token", ""),
            })
        if path.endswith("/userinfo"):
            state["userinfo_auth"] = request.headers.get("authorization")
            return httpx.Response(200, json={"sub": "user-1", "phone_number": "13800000000"})
        return httpx.Response(404, json={"error": "not_found"})


    return httpx.MockTransport(handler)


@pytest.mark.asyncio
async def test_discovery_is_cached_and_authorize_url_has_pkce():
    key1_pem, key1 = _make_key("k1")
    state = {"key1": key1, "key2": key1, "key1_pem": key1_pem}
    client = OidcClient(settings=_settings(), http_client=httpx.AsyncClient(transport=_transport(state)))

    discovery = await client.discover()
    await client.discover()
    assert discovery.token_endpoint.endswith("/token")
    assert state["discovery_calls"] == 1

    url = client.build_authorize_url(discovery, _REDIRECT_URI, "state-1", "nonce-1", "challenge-1")
    assert "code_challenge_method=S256" in url
    assert "state=state-1" in url
    assert "nonce=nonce-1" in url
    assert "client_id=client-123" in url


@pytest.mark.asyncio
async def test_exchange_code_sends_redirect_and_verifier():
    key1_pem, key1 = _make_key("k1")
    state = {"key1": key1, "key2": key1, "key1_pem": key1_pem}
    client = OidcClient(settings=_settings(), http_client=httpx.AsyncClient(transport=_transport(state)))

    tokens = await client.exchange_code("code-1", _REDIRECT_URI, "verifier-1")
    assert tokens.access_token == "access-1"
    body = state["last_token_body"]
    assert body["grant_type"] == ["authorization_code"]
    assert body["redirect_uri"] == [_REDIRECT_URI]
    assert body["code_verifier"] == ["verifier-1"]
    assert body["client_secret"] == [_CLIENT_SECRET]


@pytest.mark.asyncio
async def test_client_secret_basic_omits_body_secret():
    key1_pem, key1 = _make_key("k1")
    settings = _settings().model_copy(update={"oidc_token_auth_method": "client_secret_basic"})
    state = {"key1": key1, "key2": key1, "key1_pem": key1_pem}
    client = OidcClient(settings=settings, http_client=httpx.AsyncClient(transport=_transport(state)))

    await client.exchange_code("code-1", _REDIRECT_URI, "verifier-1")
    assert "client_secret" not in state["last_token_body"]
    assert state["last_token_headers"]["authorization"].startswith("Basic ")


@pytest.mark.asyncio
async def test_verify_id_token_success_and_nonce_mismatch():
    pem, key1 = _make_key("k1")
    state = {"key1": key1, "key2": key1, "key1_pem": pem}
    client = OidcClient(settings=_settings(), http_client=httpx.AsyncClient(transport=_transport(state)))

    claims = await client.verify_id_token(_id_token(pem, "k1", "nonce-1"), "nonce-1")
    assert claims["sub"] == "user-1"

    with pytest.raises(ValueError):
        await client.verify_id_token(_id_token(pem, "k1", "nonce-2"), "nonce-1")


@pytest.mark.asyncio
async def test_verify_id_token_rejects_wrong_audience_and_expiry():
    pem, key1 = _make_key("k1")
    state = {"key1": key1, "key2": key1, "key1_pem": pem}
    client = OidcClient(settings=_settings(), http_client=httpx.AsyncClient(transport=_transport(state)))

    with pytest.raises(ValueError):
        await client.verify_id_token(_id_token(pem, "k1", "n", aud="other-client"), "n")

    expired = int((datetime.now(timezone.utc) - timedelta(minutes=10)).timestamp())
    with pytest.raises(ValueError):
        await client.verify_id_token(_id_token(pem, "k1", "n", exp=expired), "n")


@pytest.mark.asyncio
async def test_verify_id_token_refreshes_jwks_on_kid_rotation():
    old_pem, old_key = _make_key("k1")
    new_pem, new_key = _make_key("k2")
    state = {
        "key1": old_key,
        "key2": new_key,
        "jwks_rotate": True,
    }
    client = OidcClient(settings=_settings(), http_client=httpx.AsyncClient(transport=_transport(state)))

    claims = await client.verify_id_token(_id_token(new_pem, "k2", "nonce-1"), "nonce-1")
    assert claims["sub"] == "user-1"
    assert state["jwks_calls"] >= 2


@pytest.mark.asyncio
async def test_verify_id_token_rejects_symmetric_algorithm():
    pem, key1 = _make_key("k1")
    state = {"key1": key1, "key2": key1, "key1_pem": pem}
    client = OidcClient(settings=_settings(), http_client=httpx.AsyncClient(transport=_transport(state)))

    now = int(datetime.now(timezone.utc).timestamp())
    token = jwt.encode(
        {"iss": _ISSUER, "aud": _CLIENT_ID, "sub": "u", "nonce": "n", "iat": now, "exp": now + 600},
        "shared-secret",
        algorithm="HS256",
        headers={"kid": "k1"},
    )
    with pytest.raises(ValueError):
        await client.verify_id_token(token, "n")


@pytest.mark.asyncio
async def test_userinfo_and_client_credentials():
    pem, key1 = _make_key("k1")
    state = {"key1": key1, "key2": key1, "key1_pem": pem}
    client = OidcClient(settings=_settings(), http_client=httpx.AsyncClient(transport=_transport(state)))

    info = await client.fetch_userinfo("access-1")
    assert info["phone_number"] == "13800000000"
    assert state["userinfo_auth"] == "Bearer access-1"

    tokens = await client.get_client_credentials_token("svc", "svc-secret")
    assert tokens.access_token == "access-1"
    body = state["last_token_body"]
    assert body["grant_type"] == ["client_credentials"]
    assert body["client_id"] == ["svc"]
