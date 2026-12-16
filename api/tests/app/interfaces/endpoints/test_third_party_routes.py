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

"""第三方登录路由契约与开关关闭态单元测试。"""
import pytest
from fastapi import HTTPException

from app.application.errors.exceptions import NotFoundError
from app.application.identity.third_party.service import (
    ThirdPartyBindResult,
    ThirdPartyLoginResult,
    ThirdPartyRegistrationRequiredResult,
)
from app.domain.app_config.models.app_config import AuthConfig
from app.domain.identity.models.user import User, UserRole
from app.interfaces.http.identity.auth_routes import get_login_methods
from app.interfaces.http.identity.third_party_routes import (
    complete_third_party_registration,
    list_third_party_bindings,
    request_third_party_registration_challenge,
    third_party_authorize,
    third_party_callback,
    unbind_third_party_identity,
)
from app.interfaces.schemas.identity.third_party import (
    ThirdPartyCallbackRequest,
    ThirdPartyCompleteRegistrationRequest,
    ThirdPartyRegistrationChallengeRequest,
)


class FakeAppConfigService:
    def __init__(self, third_party_enabled: bool = True) -> None:
        self._config = AuthConfig(third_party_enabled=third_party_enabled)

    async def get_auth_config(self) -> AuthConfig:
        return self._config


class FakeThirdPartyService:
    def __init__(self) -> None:
        self.enabled = True
        self.error: Exception | None = None
        self.last_complete_args: tuple[str, str, str] | None = None
        self.result = ThirdPartyLoginResult(
            user=User(username="alice", role=UserRole.USER, display_name="Alice"),
            access_token="access",
            refresh_token="refresh",
        )

    async def is_user_side_enabled(self) -> bool:
        return self.enabled

    async def list_enabled_providers(self):
        class P:
            code = "github"
            display_name = "GitHub"
            icon_url = None

        return [P()] if self.enabled else []

    async def build_authorize(self, **kwargs):
        if self.error:
            raise self.error
        return "https://github.com/login/oauth/authorize?state=s", "https://app/callback"

    async def enforce_callback_rate_limit(self, provider_code: str, client_ip: str) -> None:
        if self.error:
            raise self.error

    async def complete(self, provider_code: str, authorization_code: str, state: str):
        if self.error:
            raise self.error
        self.last_complete_args = (provider_code, authorization_code, state)
        return self.result

    async def list_bindings(self, user_id: str):
        if self.error:
            raise self.error
        return [{
            "id": "id-1", "provider_code": "github", "display_name": "GitHub",
            "icon_url": None, "username": "alice", "avatar": None,
            "bound_at": None, "last_login_at": None, "subject_masked": "gh-***-1",
        }]

    async def unbind(self, user_id: str, binding_id: str) -> None:
        if self.error:
            raise self.error

    async def request_registration_challenge(self, pending_token: str, channel: str, address: str):
        if self.error:
            raise self.error
        return {"challenge_id": "challenge-1", "expires_in": 600, "resend_after": 60}

    async def complete_registration(self, **kwargs):
        if self.error:
            raise self.error
        return self.result


class FakeRequest:
    client = None


@pytest.mark.asyncio
async def test_login_methods_include_third_party_when_enabled():
    response = await get_login_methods(
        app_config_service=FakeAppConfigService(),
        third_party_service=FakeThirdPartyService(),
    )
    data = response.data.model_dump()
    assert data["third_party"][0]["code"] == "github"
    assert data["sso_enabled"] is True
    assert data["phone_login_enabled"] is True


@pytest.mark.asyncio
async def test_login_methods_omit_third_party_when_disabled():
    service = FakeThirdPartyService()
    service.enabled = False
    response = await get_login_methods(
        app_config_service=FakeAppConfigService(third_party_enabled=False),
        third_party_service=service,
    )
    assert response.data.third_party is None


@pytest.mark.asyncio
async def test_login_methods_keep_existing_fields():
    response = await get_login_methods(
        app_config_service=FakeAppConfigService(),
        third_party_service=FakeThirdPartyService(),
    )
    data = response.data.model_dump()
    assert {"sso_enabled", "phone_login_enabled", "third_party_enabled", "third_party"} <= set(data.keys())


@pytest.mark.asyncio
async def test_authorize_bind_requires_login():
    with pytest.raises(HTTPException) as exc:
        await third_party_authorize(
            code="github", intent="bind", callback_uri=None, origin=None, referer=None,
            current_user_id=None, service=FakeThirdPartyService(),
        )
    assert exc.value.status_code == 401


@pytest.mark.asyncio
async def test_authorize_login_is_public():
    response = await third_party_authorize(
        code="github", intent="login", callback_uri=None, origin=None, referer=None,
        current_user_id=None, service=FakeThirdPartyService(),
    )
    assert response.data.authorize_url.startswith("https://github.com/")


@pytest.mark.asyncio
async def test_callback_login_response_shape():
    service = FakeThirdPartyService()
    response = await third_party_callback(
        code="github",
        request=ThirdPartyCallbackRequest(code="c", state="s"),
        http_request=FakeRequest(),
        service=service,
    )
    data = response.data.model_dump()
    assert service.last_complete_args == ("github", "c", "s")
    assert data["bound"] is True
    assert data["access_token"] == "access"
    assert data["user_id"]


@pytest.mark.asyncio
async def test_callback_bind_response_shape():
    service = FakeThirdPartyService()
    service.result = ThirdPartyBindResult(provider_code="github", subject_masked="gh-***-1")
    response = await third_party_callback(
        code="github",
        request=ThirdPartyCallbackRequest(code="c", state="s"),
        http_request=FakeRequest(),
        service=service,
    )
    data = response.data.model_dump()
    assert data == {"bound": True, "provider_code": "github", "subject_masked": "gh-***-1"}


@pytest.mark.asyncio
async def test_bindings_and_unbind_contract():
    response = await list_third_party_bindings(
        current_user_id="user-1", service=FakeThirdPartyService(),
    )
    assert response.data.bindings[0].provider_code == "github"

    removed = await unbind_third_party_identity(
        binding_id="id-1", current_user_id="user-1", service=FakeThirdPartyService(),
    )
    assert removed.data.removed is True


@pytest.mark.asyncio
async def test_callback_pending_registration_response_shape():
    service = FakeThirdPartyService()
    service.result = ThirdPartyRegistrationRequiredResult(
        pending_token="pending-token", contact_requirement="email", expires_in=900,
    )
    response = await third_party_callback(
        code="github",
        request=ThirdPartyCallbackRequest(code="c", state="s"),
        http_request=FakeRequest(),
        service=service,
    )
    data = response.data.model_dump()
    assert data == {
        "registration_required": True,
        "pending_token": "pending-token",
        "contact_requirement": "email",
        "expires_in": 900,
    }
    assert "access_token" not in data


@pytest.mark.asyncio
async def test_registration_challenge_and_completion_contract():
    service = FakeThirdPartyService()

    challenge = await request_third_party_registration_challenge(
        request=ThirdPartyRegistrationChallengeRequest(
            pending_token="pending-token", channel="email", address="alice@example.com",
        ),
        service=service,
    )
    assert challenge.data["challenge_id"] == "challenge-1"

    completed = await complete_third_party_registration(
        code="github",
        request=ThirdPartyCompleteRegistrationRequest(
            pending_token="pending-token",
            challenge_id="challenge-1",
            address="alice@example.com",
            verification_code="123456",
            username="alice",
            password="correct horse battery",
        ),
        service=service,
    )
    assert completed.data.access_token == "access"
    assert completed.data.username == "alice"


@pytest.mark.asyncio
async def test_route_returns_404_when_global_gate_closed():
    service = FakeThirdPartyService()
    service.error = NotFoundError("This sign-in method is unavailable")
    with pytest.raises(NotFoundError):
        await third_party_authorize(
            code="github", intent="login", callback_uri=None, origin=None, referer=None,
            current_user_id=None, service=service,
        )
    with pytest.raises(NotFoundError):
        await list_third_party_bindings(current_user_id="user-1", service=service)
