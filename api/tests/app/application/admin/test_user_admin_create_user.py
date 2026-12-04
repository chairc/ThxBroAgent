"""Tests for super-admin user creation application behavior."""
from types import SimpleNamespace

import pytest

from app.application.admin.services.user_admin_service import UserAdminService
from app.application.errors.exceptions import BadRequestError
from app.core.security import verify_password
from app.domain.identity.models.user import User, UserRole


class FakeUow:
    def __init__(self, users=None) -> None:
        self.users = users or []
        self.user = SimpleNamespace(
            get_by_username=self.get_by_username,
            get_by_phone=self.get_by_phone,
            get_by_email=self.get_by_email,
            save=self.save,
        )

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def get_by_username(self, value):
        return next((user for user in self.users if user.username == value), None)

    async def get_by_phone(self, value):
        return next((user for user in self.users if user.phone == value), None)

    async def get_by_email(self, value):
        return next((user for user in self.users if (user.email or "").casefold() == value), None)

    async def save(self, user):
        self.users.append(user)


def _service(uow):
    return UserAdminService(lambda: uow, asset_service=object())


@pytest.mark.asyncio
async def test_manual_user_creation_hashes_password_and_defaults_to_user_role():
    uow = FakeUow()

    result = await _service(uow).create_user(
        "alice", "correct horse battery", email="Alice@example.test",
    )

    created = uow.users[0]
    assert created.role is UserRole.USER
    assert created.hashed_password != "correct horse battery"
    assert verify_password("correct horse battery", created.hashed_password)
    assert result.email == "alice@example.test"
    assert "password" not in result.model_dump()


@pytest.mark.asyncio
async def test_manual_user_creation_rejects_duplicate_details_and_super_admin_role():
    existing = User(
        id="existing", username="alice", phone="+14155550123",
        email="alice@example.test", role=UserRole.USER,
    )
    service = _service(FakeUow([existing]))

    for details in (
        {"username": "alice", "phone": "+14155550124"},
        {"username": "bob", "phone": "+14155550123"},
        {"username": "bob", "email": "ALICE@example.test"},
        {"username": "root", "phone": "+14155550125", "role": "super_admin"},
    ):
        with pytest.raises(BadRequestError):
            await service.create_user(password="correct horse battery", **details)


@pytest.mark.asyncio
async def test_manual_user_creation_requires_contact_channel():
    with pytest.raises(BadRequestError):
        await _service(FakeUow()).create_user("alice", "correct horse battery")
