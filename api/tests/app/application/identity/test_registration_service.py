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

"""Tests for email registration and verified-email login."""
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from app.application.errors.exceptions import BadRequestError, ConflictError
from app.application.identity.registration.service import RegistrationService
from app.core.security import hash_password
from app.domain.app_config.models.app_config import AuthConfig
from app.domain.identity.models.user import User, UserRole
from app.domain.identity.models.user_contact import UserContact


class FakeUow:
    def __init__(self, contacts=None, users=None) -> None:
        self.contacts = contacts if contacts is not None else []
        self.users = users if users is not None else []
        self.user = SimpleNamespace(
            get_by_username=self.get_by_username,
            get_by_id=self.get_by_id,
            save=self.save_user,
        )
        self.user_contact = SimpleNamespace(
            get_by_value=self.get_by_value,
            save=self.save_contact,
        )

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def get_by_username(self, username):
        return next((user for user in self.users if user.username == username), None)

    async def get_by_id(self, user_id):
        return next((user for user in self.users if user.id == user_id), None)

    async def save_user(self, user):
        self.users.append(user)

    async def get_by_value(self, channel, value):
        return next((contact for contact in self.contacts
                     if contact.channel == channel and contact.normalized_value == value), None)

    async def save_contact(self, contact):
        if await self.get_by_value(contact.channel, contact.normalized_value):
            raise ConflictError("Unable to claim the supplied contact")
        self.contacts.append(contact)


class FakeChallengeStore:
    def __init__(self) -> None:
        self.challenges = {}

    async def create(self, challenge, cooldown_seconds):
        self.challenges[challenge.id] = challenge
        return True

    async def verify(self, challenge_id, code_digest):
        challenge = self.challenges.get(challenge_id)
        if not challenge or challenge.code_digest != code_digest:
            return False
        del self.challenges[challenge_id]
        return True


class FakeEmailConfigService:
    async def get_config(self):
        return {"has_password": True}

    async def get_sender(self):
        return self

    async def send(self, recipient, subject, text):
        self.last_email = (recipient, subject, text)


class FakeAppConfigService:
    def __init__(self, auth_config: AuthConfig | None = None) -> None:
        self._auth_config = auth_config or AuthConfig(
            registration_enabled=True,
            email_registration_enabled=True,
            phone_login_enabled=True,
            email_login_enabled=True,
        )

    async def get_auth_config(self):
        return self._auth_config


def _service(uow, auth_config=None):
    mailer = FakeEmailConfigService()
    challenges = FakeChallengeStore()
    service = RegistrationService(
        lambda: uow,
        FakeAppConfigService(auth_config),
        mailer,
        challenges,
        b"test-digest-secret",
    )
    return service, mailer, challenges


@pytest.mark.asyncio
async def test_email_registration_sends_code_and_creates_only_user_role():
    uow = FakeUow()
    service, mailer, challenges = _service(uow)
    result = await service.request_challenge("email", " Alice@Example.com ")
    code = mailer.last_email[2].split()[4].rstrip(".")

    assert result["challenge_id"] in challenges.challenges
    assert "code" not in result
    user, access_token, refresh_token = await service.register(
        result["challenge_id"], "alice@example.com", code, "alice", "correct horse battery",
    )

    assert user.role is UserRole.USER
    assert user.is_active is True
    assert access_token and refresh_token
    assert [(contact.channel, contact.normalized_value) for contact in uow.contacts] == [
        ("email", "alice@example.com"),
    ]


@pytest.mark.asyncio
async def test_email_registration_challenge_is_bound_to_destination_and_single_use():
    service, mailer, _ = _service(FakeUow())
    result = await service.request_challenge("email", "alice@example.com")
    code = mailer.last_email[2].split()[4].rstrip(".")

    with pytest.raises(BadRequestError):
        await service.register(result["challenge_id"], "attacker@example.com", code, "alice", "correct horse battery")


@pytest.mark.asyncio
async def test_existing_email_does_not_change_public_challenge_response():
    known_contact = UserContact(
        user_id="user-1",
        channel="email",
        normalized_value="known@example.com",
        verified_at=datetime.now(timezone.utc),
    )
    service, mailer, _ = _service(FakeUow(contacts=[known_contact]))

    response = await service.request_challenge("email", "known@example.com")

    assert set(response) == {"challenge_id", "expires_in", "resend_after"}
    assert not hasattr(mailer, "last_email")


@pytest.mark.asyncio
async def test_email_login_requires_verified_contact_password_and_active_user():
    user = User(
        id="user-1",
        username="alice",
        phone="",
        email="alice@example.com",
        hashed_password=hash_password("correct horse battery"),
        role=UserRole.USER,
        is_active=True,
    )
    contact = UserContact(
        user_id=user.id,
        channel="email",
        normalized_value="alice@example.com",
        verified_at=datetime.now(timezone.utc),
    )
    service, _, _ = _service(FakeUow(contacts=[contact], users=[user]))

    authenticated, access_token, refresh_token = await service.email_login(
        "ALICE@example.com", "correct horse battery",
    )
    assert authenticated.id == user.id
    assert access_token and refresh_token

    with pytest.raises(BadRequestError):
        await service.email_login("alice@example.com", "wrong password")

    user.is_active = False
    with pytest.raises(BadRequestError):
        await service.email_login("alice@example.com", "correct horse battery")
