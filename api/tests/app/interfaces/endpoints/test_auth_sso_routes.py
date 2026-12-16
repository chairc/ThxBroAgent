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

"""SSO 路由契约单元测试(403/503/400/成功响应字段)。"""
import pytest
from fastapi.responses import JSONResponse

from app.application.errors.exceptions import BadRequestError, ServiceUnavailableError
from app.domain.app_config.models.app_config import AuthConfig
from app.interfaces.http.identity.auth_routes import get_sso_config, sso_callback
from app.interfaces.schemas.identity.auth import SSOCallbackRequest
from app.domain.identity.models.user import User, UserRole


class FakeAppConfigService:
    def __init__(self, sso_enabled: bool = True) -> None:
        self._config = AuthConfig(sso_enabled=sso_enabled, phone_login_enabled=True)

    async def get_auth_config(self) -> AuthConfig:
        return self._config


class FakeOidcLoginService:
    def __init__(self) -> None:
        self.error: Exception | None = None

    async def build_login_config(self, callback_uri=None, origin=None, referer=None):
        if self.error:
            raise self.error
        return (
            "https://idp.example.com/authorize?state=s",
            "https://app.example.com/callback",
            "https://idp.example.com/logout?post_logout_redirect_uri=",
        )

    async def complete_login(self, code: str, state):
        if self.error:
            raise self.error
        user = User(username="alice", role=UserRole.USER, display_name="Alice", avatar=None)
        return user, "access", "refresh"


@pytest.mark.asyncio
async def test_get_sso_config_returns_unchanged_contract_fields():
    result = await get_sso_config(
        callback_uri=None, origin=None, referer=None,
        oidc_login_service=FakeOidcLoginService(),
    )
    assert set(result.data.model_dump().keys()) == {"authorize_url", "callback_url", "logout_url"}


@pytest.mark.asyncio
async def test_get_sso_config_returns_503_when_not_configured():
    service = FakeOidcLoginService()
    service.error = ServiceUnavailableError("单点登录未配置")
    with pytest.raises(ServiceUnavailableError):
        await get_sso_config(
            callback_uri=None, origin=None, referer=None, oidc_login_service=service,
        )


@pytest.mark.asyncio
async def test_callback_is_forbidden_when_sso_disabled():
    response = await sso_callback(
        request=SSOCallbackRequest(code="c", state="s"),
        oidc_login_service=FakeOidcLoginService(),
        app_config_service=FakeAppConfigService(sso_enabled=False),
        locale="zh-CN",
    )
    assert isinstance(response, JSONResponse)
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_callback_success_shape_and_missing_state_error():
    response = await sso_callback(
        request=SSOCallbackRequest(code="c", state="s"),
        oidc_login_service=FakeOidcLoginService(),
        app_config_service=FakeAppConfigService(),
        locale="zh-CN",
    )
    data = response.data.model_dump()
    assert set(data.keys()) == {
        "access_token", "refresh_token", "token_type",
        "user_id", "username", "role", "display_name", "avatar",
    }

    service = FakeOidcLoginService()
    service.error = BadRequestError("缺少登录状态")
    with pytest.raises(BadRequestError):
        await sso_callback(
            request=SSOCallbackRequest(code="c", state=None),
            oidc_login_service=service,
            app_config_service=FakeAppConfigService(),
            locale="zh-CN",
        )
