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

"""Tests for super-admin user creation application behavior."""
from types import SimpleNamespace

import pytest

from app.application.admin.services.user_admin_service import UserAdminService
from app.application.errors.exceptions import BadRequestError
from app.core.security import verify_password
from app.domain.identity.models.user import User, UserRole


class FakeUow:
    def __init__(self, users=None, platform_roles=None) -> None:
        self.users = users or []
        self.contacts = []
        self.platform_roles = platform_roles or []
        self.user = SimpleNamespace(
            get_by_username=self.get_by_username,
            get_by_phone=self.get_by_phone,
            get_by_email=self.get_by_email,
            get_by_id=self.get_by_id,
            save=self.save,
        )
        self.user_contact = SimpleNamespace(
            get_by_value=self.get_contact_by_value,
            save=self.save_contact,
            delete_by_user_and_channel=self.delete_contact_by_user_and_channel,
        )
        self.access_control = SimpleNamespace(list_platform_roles=self.list_platform_roles)

    async def list_platform_roles(self):
        """平台角色列表（默认无平台角色记录，回退内置文案）"""
        return self.platform_roles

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

    async def get_by_id(self, value):
        return next((user for user in self.users if user.id == value), None)

    async def save(self, user):
        self.users.append(user)

    async def get_contact_by_value(self, channel, value):
        return next(
            (contact for contact in self.contacts
             if contact.channel == channel and contact.normalized_value == value),
            None,
        )

    async def save_contact(self, contact):
        self.contacts.append(contact)

    async def delete_contact_by_user_and_channel(self, user_id, channel):
        self.contacts = [
            contact for contact in self.contacts
            if not (contact.user_id == user_id and contact.channel == channel)
        ]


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
    assert [(contact.channel, contact.normalized_value) for contact in uow.contacts] == [
        ("email", "alice@example.test"),
    ]


@pytest.mark.asyncio
async def test_profile_email_update_keeps_verified_contact_in_sync():
    user = User(
        id="user-1", username="alice", phone="", email="old@example.test",
        role=UserRole.USER,
    )
    uow = FakeUow([user])
    uow.contacts.append(SimpleNamespace(
        user_id=user.id, channel="email", normalized_value="old@example.test",
    ))

    await _service(uow).update_user_profile(user.id, email="New@Example.test")

    assert user.email == "new@example.test"
    assert [(contact.channel, contact.normalized_value) for contact in uow.contacts] == [
        ("email", "new@example.test"),
    ]

    await _service(uow).update_user_profile(user.id, email="")

    assert user.email is None
    assert uow.contacts == []


@pytest.mark.asyncio
async def test_set_user_password_rejects_super_admin_target():
    """admin.users.write 不得重置受保护超管账户的密码"""
    root = User(id="root-1", username="root", phone="", role=UserRole.SUPER_ADMIN)
    uow = FakeUow([root])

    with pytest.raises(BadRequestError):
        await _service(uow).set_user_password(root.id, "correct horse battery")


@pytest.mark.asyncio
async def test_created_user_role_name_comes_from_platform_role_table():
    """新建用户返回的角色显示名取自平台角色表，缺失时由前端回退内置文案"""
    uow = FakeUow(platform_roles=[SimpleNamespace(key="user", name="Member")])

    result = await _service(uow).create_user(
        "alice", "correct horse battery", email="alice@example.test",
    )

    assert result.role_name == "Member"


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
