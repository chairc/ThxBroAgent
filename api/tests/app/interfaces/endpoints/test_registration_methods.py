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

"""Tests for the public registration capability endpoint."""
import pytest

from app.domain.app_config.models.app_config import AuthConfig
from app.interfaces.http.identity.auth_routes import get_registration_methods


class FakeAppConfigService:
    def __init__(self, config: AuthConfig) -> None:
        self.config = config

    async def get_auth_config(self) -> AuthConfig:
        return self.config


class FakeThirdPartyService:
    def __init__(self, enabled: bool) -> None:
        self.enabled = enabled

    async def is_user_side_enabled(self) -> bool:
        return self.enabled


class FakeEmailConfigService:
    async def get_config(self) -> dict:
        return {"has_password": True}


@pytest.mark.asyncio
async def test_registration_is_closed_by_default_and_phone_email_stay_unavailable():
    config = AuthConfig()
    result = await get_registration_methods(
        FakeAppConfigService(config), FakeThirdPartyService(enabled=True), FakeEmailConfigService(),
    )

    assert result.data.enabled is False
    assert result.data.methods == []


@pytest.mark.asyncio
async def test_registration_methods_expose_only_ready_third_party_channel():
    config = AuthConfig(
        registration_enabled=True,
        email_registration_enabled=True,
        third_party_registration_enabled=True,
    )
    result = await get_registration_methods(
        FakeAppConfigService(config), FakeThirdPartyService(enabled=True),
        FakeEmailConfigService(),
    )

    assert [method.code for method in result.data.methods] == ["email", "third_party"]
