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

"""Tests for self-service account deletion, freeze, recovery and admin review."""
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from app.application.errors.exceptions import (
    BadRequestError,
    ConflictError,
    ForbiddenError,
)
from app.application.identity.deletion.service import AccountDeletionService
from app.application.identity.registration.service import RegistrationService
from app.core.security import hash_password
from app.application.admin.models import AdminAssetImpactResponse
from app.domain.identity.models.user import User, UserRole
from app.domain.identity.models.user_contact import UserContact


class FakeUserRepository:
    def __init__(self, users=None) -> None:
        self.users = {user.id: user for user in (users or [])}

    async def get_by_id(self, user_id):
        return self.users.get(user_id)

    async def get_by_id_for_update(self, user_id):
        return self.users.get(user_id)

    async def get_by_username(self, username):
        return next((u for u in self.users.values() if u.username == username), None)

    async def save(self, user):
        self.users[user.id] = user

    async def list_by_role(self, role, active_only=False):
        return [
            u for u in self.users.values()
            if u.role.value == role and (u.is_active or not active_only)
        ]

    async def list_pending_deletion(self):
        return [u for u in self.users.values() if u.deletion_due_at]


class FakeContactRepository:
    def __init__(self, contacts=None) -> None:
        self.contacts = contacts or []

    async def list_for_user(self, user_id):
        return [c for c in self.contacts if c.user_id == user_id]

    async def get_by_value(self, channel, value):
        return next(
            (c for c in self.contacts
             if c.channel == channel and c.normalized_value == value),
            None,
        )


class FakeIdentityRepository:
    def __init__(self, identities=None) -> None:
        self.identities = identities or []

    async def list_by_user(self, user_id):
        return [i for i in self.identities if i.user_id == user_id]


class FakeCleanupRepository:
    def __init__(self) -> None:
        self.cancelled = 0

    async def cancel_pending_messages(self, user_id):
        self.cancelled += 1
        return 1


class FakeUow:
    def __init__(self, users=None, contacts=None, identities=None) -> None:
        self.user = FakeUserRepository(users)
        self.user_contact = FakeContactRepository(contacts)
        self.user_identity = FakeIdentityRepository(identities)
        self.account_cleanup = FakeCleanupRepository()

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False


class FakeAssetService:
    def __init__(self) -> None:
        self.disposed: list[tuple[str, str]] = []

    async def collect_asset_impact(self, uow, user_id):
        return AdminAssetImpactResponse(user_id=user_id, exists=True)

    async def dispose_owned_assets(self, uow, user, operator_id, **kwargs):
        self.disposed.append((user.id, operator_id))
        return {}


class FakeRegistrationService:
    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []

    async def send_verification_code(self, address, purpose):
        self.sent.append((address, purpose))
        return {"challenge_id": "challenge-1", "expires_in": 600, "resend_after": 60}

    async def verify_verification_code(self, challenge_id, address, code, purpose):
        if challenge_id == "challenge-1" and code == "123456":
            return address.strip().casefold()
        return None


def _service(uow, assets=None, registration=None, pauser=None, resumer=None):
    return AccountDeletionService(
        uow_factory=lambda: uow,
        registration_service=registration or FakeRegistrationService(),
        asset_service=assets or FakeAssetService(),
        automation_pauser=pauser,
        automation_resumer=resumer,
    )


def _user(**overrides) -> User:
    data = {
        "username": "alice",
        "hashed_password": hash_password("correct horse battery"),
        "role": UserRole.USER,
        "is_active": True,
    }
    data.update(overrides)
    return User(**data)


def _email_contact(user: User, email="alice@example.com") -> UserContact:
    return UserContact(
        user_id=user.id,
        channel="email",
        normalized_value=email,
        verified_at=datetime.now(),
    )


@pytest.mark.asyncio
async def test_preview_lists_supported_verification_methods():
    user = _user()
    uow = FakeUow(users=[user], contacts=[_email_contact(user)])
    result = await _service(uow).preview(user.id)

    assert result["verification_methods"] == ["password", "email"]
    assert result["grace_days"] == 30
    assert result["assets"].user_id == user.id


@pytest.mark.asyncio
async def test_request_deletion_freezes_account_and_disposes_assets():
    user = _user()
    admin = _user(username="root", role=UserRole.SUPER_ADMIN)
    assets = FakeAssetService()
    uow = FakeUow(users=[user, admin])
    service = _service(uow, assets=assets)

    result = await service.request_deletion(user.id, "password", password="correct horse battery")

    assert result["accepted"] is True
    assert user.is_active is False
    assert user.deletion_original_active is True
    assert user.auth_version == 1
    assert user.deletion_due_at - user.deletion_requested_at == timedelta(days=30)
    assert assets.disposed == [(user.id, admin.id)]


@pytest.mark.asyncio
async def test_super_admin_cannot_self_delete():
    admin = _user(role=UserRole.SUPER_ADMIN)
    service = _service(FakeUow(users=[admin]))

    with pytest.raises(ForbiddenError):
        await service.request_deletion(admin.id, "password", password="correct horse battery")

    assert admin.is_active is True
    assert admin.deletion_due_at is None


@pytest.mark.asyncio
async def test_wrong_password_does_not_freeze():
    user = _user()
    admin = _user(username="root", role=UserRole.SUPER_ADMIN)
    service = _service(FakeUow(users=[user, admin]))

    with pytest.raises(BadRequestError):
        await service.request_deletion(user.id, "password", password="wrong")

    assert user.is_active is True
    assert user.auth_version == 0


@pytest.mark.asyncio
async def test_email_verification_freezes_account():
    user = _user()
    admin = _user(username="root", role=UserRole.SUPER_ADMIN)
    uow = FakeUow(users=[user, admin], contacts=[_email_contact(user)])
    service = _service(uow)

    result = await service.request_deletion(
        user.id, "email", challenge_id="challenge-1", verification_code="123456",
    )

    assert result["accepted"] is True
    assert user.is_active is False


@pytest.mark.asyncio
async def test_challenge_requires_verified_email():
    user = _user()
    registration = FakeRegistrationService()
    service = _service(FakeUow(users=[user]), registration=registration)

    with pytest.raises(BadRequestError):
        await service.request_challenge(user.id)

    assert registration.sent == []


@pytest.mark.asyncio
async def test_recovery_challenge_sends_only_for_pending_accounts():
    pending = _user(is_active=False)
    pending.deletion_due_at = datetime.now() + timedelta(days=10)
    registration = FakeRegistrationService()
    uow = FakeUow(users=[pending], contacts=[_email_contact(pending)])
    service = _service(uow, registration=registration)

    result = await service.request_recovery_challenge("alice@example.com")

    assert result["challenge_id"] == "challenge-1"
    assert registration.sent == [("alice@example.com", "account_deletion")]

    other = FakeRegistrationService()
    unknown = await _service(FakeUow(), registration=other).request_recovery_challenge(
        "nobody@example.com",
    )
    assert unknown["challenge_id"] == "invalid"
    assert other.sent == []


@pytest.mark.asyncio
async def test_cancel_restores_active_state_and_increments_version():
    user = _user(is_active=False)
    user.deletion_original_active = True
    user.deletion_requested_at = datetime.now() - timedelta(days=1)
    user.deletion_due_at = datetime.now() + timedelta(days=29)
    user.auth_version = 1
    uow = FakeUow(users=[user], contacts=[_email_contact(user)])
    service = _service(uow)

    result = await service.cancel_deletion(
        "alice@example.com", "email",
        challenge_id="challenge-1", verification_code="123456",
    )

    assert result["cancelled"] is True
    assert user.is_active is True
    assert user.deletion_due_at is None
    assert user.auth_version == 2


@pytest.mark.asyncio
async def test_cancel_rejects_account_without_pending_request():
    user = _user()
    service = _service(FakeUow(users=[user], contacts=[_email_contact(user)]))

    with pytest.raises(BadRequestError):
        await service.cancel_deletion(
            "alice@example.com", "email",
            challenge_id="challenge-1", verification_code="123456",
        )


@pytest.mark.asyncio
async def test_admin_cancel_masks_and_restores():
    user = _user(is_active=False)
    user.deletion_due_at = datetime.now() + timedelta(days=5)
    service = _service(FakeUow(users=[user]))

    pending = await service.list_pending()
    assert pending[0]["username_masked"] == "a***"

    await service.admin_cancel(user.id, "operator-1")

    assert user.is_active is True
    assert user.deletion_due_at is None


@pytest.mark.asyncio
async def test_request_deletion_pauses_automation_and_cancel_keeps_it_paused():
    user = _user()
    admin = _user(username="root", role=UserRole.SUPER_ADMIN)
    uow = FakeUow(users=[user, admin], contacts=[_email_contact(user)])
    calls: list[tuple] = []

    async def pause(user_id):
        calls.append(("pause", user_id))
        return ["task-1", "task-2"]

    async def resume(user_id, task_ids):
        calls.append(("resume", user_id, task_ids))

    service = _service(uow, pauser=pause, resumer=resume)
    await service.request_deletion(user.id, "password", password="correct horse battery")

    assert calls == [("pause", user.id)]
    assert uow.account_cleanup.cancelled == 1

    await service.cancel_deletion(
        "alice@example.com", "email",
        challenge_id="challenge-1", verification_code="123456",
    )

    # 规格要求恢复后自动化不自动重启，需用户/管理员再次确认
    assert calls == [("pause", user.id)]
    assert user.is_active is True


@pytest.mark.asyncio
async def test_wrong_password_does_not_pause_automation():
    user = _user()
    admin = _user(username="root", role=UserRole.SUPER_ADMIN)
    uow = FakeUow(users=[user, admin])
    resumed: list[tuple] = []

    async def pause(user_id):
        return ["task-1"]

    async def resume(user_id, task_ids):
        resumed.append((user_id, task_ids))

    service = _service(uow, pauser=pause, resumer=resume)
    with pytest.raises(BadRequestError):
        await service.request_deletion(user.id, "password", password="wrong")

    # 预验证失败时不会暂停自动化
    assert resumed == []


@pytest.mark.asyncio
async def test_second_request_is_rejected():
    user = _user()
    user.deletion_due_at = datetime.now() + timedelta(days=20)
    service = _service(FakeUow(users=[user]))

    with pytest.raises(ConflictError):
        await service.request_deletion(user.id, "password", password="correct horse battery")


@pytest.mark.asyncio
async def test_mail_delivery_respects_purpose_and_contact_state() -> None:
    user = _user()
    contact = _email_contact(user)
    email = contact.normalized_value
    uow = FakeUow(users=[user], contacts=[contact])
    mail = AsyncMock()
    mail.get_config.return_value = {"has_password": True}
    store = AsyncMock()
    store.create.return_value = True
    registration = RegistrationService(Mock(return_value=uow), None, mail, store, b"test")
    service = _service(uow, registration=registration)
    sender = mail.get_sender.return_value
    await registration.send_verification_code(email, "registration")
    await service.request_recovery_challenge(email)
    sender.send.assert_not_called()
    await service.request_challenge(user.id)
    assert sender.send.await_count == 1
    user.deletion_due_at = datetime.now() + timedelta(days=1)
    await service.request_recovery_challenge(email)
    assert sender.send.await_count == 2
    contact.verified_at = None
    await service.request_recovery_challenge(email)
    assert sender.send.await_count == 2


@pytest.mark.asyncio
async def test_email_challenge_is_consumed_once_and_bound_to_locked_contact() -> None:
    user = _user()
    contact = _email_contact(user)
    admin = _user(username="admin", role=UserRole.SUPER_ADMIN)
    uow = FakeUow(users=[user, admin], contacts=[contact])
    registration = AsyncMock()
    registration.verify_verification_code.side_effect = [contact.normalized_value, None]
    service = _service(uow, registration=registration)
    result = await service.request_deletion(user.id, "email", challenge_id="c", verification_code="123456")
    assert result["accepted"]
    registration.verify_verification_code.assert_awaited_once()


@pytest.mark.asyncio
async def test_email_change_during_pause_aborts_deletion() -> None:
    user = _user()
    contact = _email_contact(user)
    uow = FakeUow(users=[user], contacts=[contact])

    async def replace_contact(user_id: str) -> list[str]:
        contact.normalized_value = "changed@example.com"
        return ["task"]

    resume = AsyncMock()
    service = _service(uow, pauser=replace_contact, resumer=resume)
    with pytest.raises(BadRequestError):
        await service.request_deletion(user.id, "email", challenge_id="challenge-1", verification_code="123456")
    resume.assert_awaited_once_with(user.id, ["task"])
    assert user.is_active
