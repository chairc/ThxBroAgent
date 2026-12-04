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
            AuthConfig(registration_enabled=True, phone_registration_enabled=True),
            "SMS provider",
        ),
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
        await update_auth_config(config, service, FakeEmailConfigService(), _super_admin=object())

    assert message in error.value.msg
    assert service.updated is None
