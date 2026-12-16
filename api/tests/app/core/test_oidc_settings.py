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

"""OIDC 配置层单元测试(完整性/生产校验/白名单/认证方式回退)。"""
import pytest

from app.core.config import Settings

_ISSUER = "https://idp.example.com/realms/main"


def _prod(**overrides) -> dict:
    data = {
        "env": "production",
        "secret_key": "a" * 64,
        "cors_allowed_origins": "https://app.example.com",
        # 生产校验同时覆盖对象存储(默认 minio)
        "oss_access_key": "prod-ak",
        "oss_secret_key": "prod-sk",
        "oss_public_endpoint": "https://minio.example.com",
    }
    data.update(overrides)
    return data


def test_redirect_uri_list_dedupes_and_keeps_first():
    settings = Settings(
        env="development",
        oidc_redirect_uri="https://a.example.com/callback",
        oidc_redirect_uris="https://b.example.com/callback, https://a.example.com/callback",
    )
    assert settings.oidc_redirect_uri_list == [
        "https://a.example.com/callback",
        "https://b.example.com/callback",
    ]


def test_is_oidc_configured_requires_all_fields():
    assert Settings(env="development").is_oidc_configured is False
    settings = Settings(
        env="development",
        oidc_issuer=_ISSUER,
        oidc_client_id="cid",
        oidc_client_secret="secret",
        oidc_redirect_uri="https://app.example.com/callback",
    )
    assert settings.is_oidc_configured is True


def test_production_without_oidc_is_allowed():
    settings = Settings(**_prod())
    assert settings.is_oidc_configured is False


def test_production_partial_oidc_fails():
    with pytest.raises(ValueError, match="OIDC 配置不完整"):
        Settings(**_prod(oidc_issuer=_ISSUER))


def test_production_http_redirect_requires_exemption():
    with pytest.raises(ValueError, match="https"):
        Settings(**_prod(
            oidc_issuer=_ISSUER,
            oidc_client_id="cid",
            oidc_client_secret="secret",
            oidc_redirect_uri="http://app.example.com/callback",
        ))

    settings = Settings(**_prod(
        oidc_issuer=_ISSUER,
        oidc_client_id="cid",
        oidc_client_secret="secret",
        oidc_redirect_uri="http://app.example.com/callback",
        allow_insecure_sso=True,
    ))
    assert settings.is_oidc_configured is True


def test_invalid_token_auth_method_falls_back():
    settings = Settings(env="development", oidc_token_auth_method="unknown")
    assert settings.oidc_token_auth_method == "client_secret_post"
