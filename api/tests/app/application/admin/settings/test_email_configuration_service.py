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

"""Tests for protected SMTP configuration and test-email restrictions."""
from datetime import datetime
from types import SimpleNamespace

import pytest

from app.application.admin.settings.email_service import EmailConfigurationService
from app.application.admin.settings.service import SystemSettingsService
from app.application.errors.exceptions import BadRequestError, ForbiddenError
from app.domain.identity.models.user import User, UserRole
from app.domain.identity.models.user_contact import UserContact
from app.domain.ports.notifications.delivery import EmailDeliveryConfig


class FakeCipher:
    def encrypt(self, value: str) -> str:
        return f"cipher:{value}"

    def decrypt(self, value: str) -> str:
        return value.removeprefix("cipher:")


class FakeSender:
    def __init__(self, config: EmailDeliveryConfig) -> None:
        self.config = config
        self.sent_to: list[str] = []

    async def send(self, recipient: str, subject: str, text: str) -> None:
        self.sent_to.append(recipient)


class FakeUow:
    def __init__(self, settings=None, user=None, contacts=None) -> None:
        self.settings = settings if settings is not None else {}
        self.user_value = user
        self.contacts = contacts or []
        self.system_setting = SimpleNamespace(
            get_all=self.get_all,
            upsert_many=self.upsert_many,
        )
        self.user = SimpleNamespace(get_by_id=self.get_user)
        self.user_contact = SimpleNamespace(list_for_user=self.list_contacts)

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def get_all(self):
        return self.settings

    async def upsert_many(self, values, updated_by):
        self.settings.update(values)

    async def get_user(self, user_id):
        return self.user_value

    async def list_contacts(self, user_id):
        return self.contacts


def _service(uow: FakeUow, senders: list[FakeSender]) -> EmailConfigurationService:
    def sender_factory(config):
        sender = FakeSender(config)
        senders.append(sender)
        return sender

    return EmailConfigurationService(lambda: uow, FakeCipher(), sender_factory)


@pytest.mark.asyncio
async def test_email_config_encrypts_password_and_never_returns_it():
    uow = FakeUow()
    service = _service(uow, [])
    values = {
        "host": "smtp.example.test",
        "port": 587,
        "username": "mailer",
        "password": "smtp-private",
        "sender": "noreply@example.test",
        "use_ssl": False,
        "use_starttls": True,
    }

    response = await service.update_config(values, updated_by="admin-1")

    assert response["has_password"] is True
    assert "password" not in response
    assert uow.settings["auth.smtp"]["password"] == "cipher:smtp-private"
    assert (await service.get_config())["has_password"] is True


@pytest.mark.asyncio
async def test_test_email_uses_only_current_super_admin_verified_email():
    user = User(id="admin-1", username="root", phone="", role=UserRole.SUPER_ADMIN)
    contact = UserContact(
        id="contact-1",
        user_id=user.id,
        channel="email",
        normalized_value="root@example.test",
        verified_at=datetime(2026, 12, 4),
    )
    uow = FakeUow(
        settings={"auth.smtp": {
            "host": "smtp.example.test", "port": 587, "username": "mailer",
            "password": "cipher:smtp-private", "sender": "noreply@example.test",
            "use_ssl": False, "use_starttls": True,
        }},
        user=user,
        contacts=[contact],
    )
    senders: list[FakeSender] = []

    await _service(uow, senders).send_test(user.id)

    assert senders[0].sent_to == ["root@example.test"]


@pytest.mark.asyncio
async def test_test_email_rejects_admin_without_verified_email():
    admin = User(id="admin-1", username="admin", phone="", role=UserRole.ADMIN)
    service = _service(FakeUow(user=admin), [])

    with pytest.raises(ForbiddenError):
        await service.send_test(admin.id)

    super_admin = User(
        id="root-1", username="root", phone="", role=UserRole.SUPER_ADMIN,
    )
    with pytest.raises(BadRequestError):
        await _service(FakeUow(user=super_admin), []).send_test(super_admin.id)


@pytest.mark.asyncio
async def test_generic_system_settings_view_hides_smtp_secret():
    uow = FakeUow(settings={"auth.smtp": {"password": "cipher:private"}, "other": "value"})

    result = await SystemSettingsService(lambda: uow).get_admin_settings()

    assert "auth.smtp" not in result["overrides"]
    assert result["overrides"]["other"] == "value"


def test_generic_system_settings_reject_smtp_reserved_key():
    service = SystemSettingsService(lambda: FakeUow())

    with pytest.raises(BadRequestError) as error:
        service._validate({"auth.smtp": {"password": "plain"}})

    assert "protected email configuration API" in error.value.msg
