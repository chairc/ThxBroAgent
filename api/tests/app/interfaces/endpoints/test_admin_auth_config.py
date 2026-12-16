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

"""Tests for registration channel availability validation."""
import pytest

from app.application.errors.exceptions import BadRequestError
from app.domain.app_config.models.app_config import AuthConfig
from app.interfaces.http.admin.app_config_routes import update_auth_config


class FakeAppConfigService:
    def __init__(self) -> None:
        self.updated: AuthConfig | None = None

    async def update_auth_config(self, config: AuthConfig) -> AuthConfig:
        self.updated = config
        return config


class FakeEmailConfigService:
    async def get_config(self):
        return {"has_password": False}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("config", "message"),
    [
        (
            AuthConfig(registration_enabled=True, email_registration_enabled=True),
            "SMTP",
        ),
        (
            AuthConfig(
                registration_enabled=True,
                third_party_registration_enabled=True,
                third_party_contact_requirement="email",
            ),
            "verification",
        ),
    ],
)
async def test_update_rejects_unavailable_registration_channels(config, message):
    service = FakeAppConfigService()

    with pytest.raises(BadRequestError) as error:
        await update_auth_config(config, service, FakeEmailConfigService())

    assert message in error.value.msg
    assert service.updated is None
