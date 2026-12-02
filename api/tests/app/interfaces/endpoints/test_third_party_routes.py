#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""第三方登录路由契约与开关关闭态单元测试。"""
import pytest
from fastapi import HTTPException

from app.application.errors.exceptions import NotFoundError
from app.application.identity.third_party.service import (
    ThirdPartyBindResult,
    ThirdPartyLoginResult,
)
from app.domain.app_config.models.app_config import AuthConfig
from app.domain.identity.models.user import User, UserRole
from app.interfaces.http.identity.auth_routes import get_login_methods
from app.interfaces.http.identity.third_party_routes import (
    list_third_party_bindings,
    third_party_authorize,
    third_party_callback,
    unbind_third_party_identity,
)
from app.interfaces.schemas.identity.third_party import ThirdPartyCallbackRequest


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
    assert data["password_enabled"] is True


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
    assert set(data.keys()) == {"sso_enabled", "password_enabled", "third_party_enabled", "third_party"}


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
