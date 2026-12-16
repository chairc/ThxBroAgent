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

"""MCP service_account 令牌服务单元测试(显式端点/发现端点/缓存/临期刷新)。"""
from types import SimpleNamespace
from typing import Optional

import pytest

from app.application.identity.token.service import McpServiceTokenService
from app.domain.app_config.models.app_config import MCPServiceAuthConfig
from app.infrastructure.external.sso.oidc_client import OidcTokenSet


class FakeRedis:
    def __init__(self) -> None:
        self.store: dict[str, str] = {}

    async def set(self, key: str, value: str, ex: Optional[int] = None) -> bool:
        self.store[key] = value
        return True

    async def get(self, key: str) -> Optional[str]:
        return self.store.get(key)

    async def delete(self, key: str) -> None:
        self.store.pop(key, None)


class FakeRedisClient:
    def __init__(self, fake: FakeRedis) -> None:
        self.client = fake


class FakeOidcClient:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    async def get_client_credentials_token(self, client_id, client_secret, scope=None, token_endpoint=None):
        self.calls.append({
            "client_id": client_id,
            "client_secret": client_secret,
            "scope": scope,
            "token_endpoint": token_endpoint,
        })
        return OidcTokenSet(access_token=f"token-{len(self.calls)}", expires_in=3600)


def _server(token_endpoint: Optional[str] = None):
    return SimpleNamespace(
        url="https://mcp.example.com/mcp",
        service_auth=MCPServiceAuthConfig(
            client_id="svc-1",
            client_secret="svc-secret",
            token_endpoint=token_endpoint,
        ),
    )


@pytest.mark.asyncio
async def test_explicit_token_endpoint_is_forwarded_and_token_cached():
    fake_redis = FakeRedis()
    oidc = FakeOidcClient()
    service = McpServiceTokenService(
        sso_client=oidc,
        redis_client=FakeRedisClient(fake_redis),
        clock=lambda: 1000.0,
    )

    token = await service.get_valid_token(_server("https://idp.example.com/custom/token"))
    assert token == "token-1"
    assert oidc.calls[0]["token_endpoint"] == "https://idp.example.com/custom/token"

    token_again = await service.get_valid_token(_server("https://idp.example.com/custom/token"))
    assert token_again == "token-1"
    assert len(oidc.calls) == 1


@pytest.mark.asyncio
async def test_empty_endpoint_uses_oidc_discovery():
    oidc = FakeOidcClient()
    service = McpServiceTokenService(
        sso_client=oidc,
        redis_client=FakeRedisClient(FakeRedis()),
        clock=lambda: 1000.0,
    )

    await service.get_valid_token(_server(None))
    assert oidc.calls[0]["token_endpoint"] is None


@pytest.mark.asyncio
async def test_expiring_token_is_refreshed():
    now = {"value": 1000.0}
    oidc = FakeOidcClient()
    service = McpServiceTokenService(
        sso_client=oidc,
        redis_client=FakeRedisClient(FakeRedis()),
        clock=lambda: now["value"],
    )
    server = _server("https://idp.example.com/token")

    assert await service.get_valid_token(server) == "token-1"
    now["value"] += 3600 - 60
    assert await service.get_valid_token(server) == "token-2"
    assert len(oidc.calls) == 2


@pytest.mark.asyncio
async def test_missing_credentials_returns_none():
    service = McpServiceTokenService(
        sso_client=FakeOidcClient(),
        redis_client=FakeRedisClient(FakeRedis()),
        clock=lambda: 1000.0,
    )
    server = SimpleNamespace(
        url="https://mcp.example.com/mcp",
        service_auth=MCPServiceAuthConfig(client_id="", client_secret=""),
    )
    assert await service.get_valid_token(server) is None
