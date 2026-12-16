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

"""第三方登录、绑定与解绑应用服务单元测试。"""
from datetime import datetime

import pytest

from app.application.errors.exceptions import (
    BadRequestError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
)
from app.application.identity.third_party.service import (
    ThirdPartyBindResult,
    ThirdPartyLoginResult,
    ThirdPartyLoginService,
    ThirdPartyRegistrationRequiredResult,
)
from app.domain.app_config.models.app_config import AuthConfig
from app.domain.identity.models.third_party import (
    SUBJECT_TYPE_OPENID,
    SUBJECT_TYPE_PROVIDER,
    SUBJECT_TYPE_UNIONID,
    ExternalProfile,
    IdentityProvider,
    OAuthTokenResult,
    ThirdPartyIntent,
    UserIdentity,
)
from app.domain.identity.models.user import User, UserRole
from app.domain.identity.models.user_contact import UserContact


class FakeUserRepository:
    def __init__(self) -> None:
        self.users: dict[str, User] = {}

    async def save(self, user: User) -> None:
        self.users[user.id] = user

    async def get_by_id(self, user_id: str):
        return self.users.get(user_id)

    async def get_by_id_for_update(self, user_id: str):
        return self.users.get(user_id)

    async def get_by_username(self, username: str):
        return next((u for u in self.users.values() if u.username == username), None)


class FakeIdentityProviderRepository:
    def __init__(self) -> None:
        self.providers: dict[str, IdentityProvider] = {}

    async def get_all(self):
        return list(self.providers.values())

    async def get_by_code(self, code: str):
        return self.providers.get(code)

    async def save(self, provider: IdentityProvider) -> None:
        self.providers[provider.code] = provider


class FakeUserIdentityRepository:
    def __init__(self, fail_once: bool = False) -> None:
        self.identities: dict[str, UserIdentity] = {}
        self.fail_once = fail_once

    async def get_by_id(self, identity_id: str):
        return self.identities.get(identity_id)

    async def get_by_subject(self, provider_code: str, subject_type: str, subject: str):
        return next(
            (i for i in self.identities.values()
             if i.provider_code == provider_code
             and i.subject_type == subject_type
             and i.subject == subject),
            None,
        )

    async def get_by_user_and_provider(self, user_id: str, provider_code: str):
        return next(
            (i for i in self.identities.values()
             if i.user_id == user_id and i.provider_code == provider_code),
            None,
        )

    async def list_by_user(self, user_id: str):
        return [i for i in self.identities.values() if i.user_id == user_id]

    async def save(self, identity: UserIdentity) -> None:
        # 模拟并发唯一约束冲突：首次写入抛出，重试时已存在则放行
        existing_subject = await self.get_by_subject(
            identity.provider_code, identity.subject_type, identity.subject,
        )
        if existing_subject and existing_subject.id != identity.id:
            raise ConflictError("This third-party account has already been linked to another user")
        existing_user = await self.get_by_user_and_provider(identity.user_id, identity.provider_code)
        if existing_user and existing_user.id != identity.id:
            raise ConflictError("This account has already linked another identity for this provider; unlink it first")
        self.identities[identity.id] = identity

    async def delete(self, identity_id: str) -> None:
        self.identities.pop(identity_id, None)

    async def count_by_user(self, user_id: str) -> int:
        return sum(1 for i in self.identities.values() if i.user_id == user_id)

    async def count_by_provider(self, provider_code: str) -> int:
        return sum(1 for i in self.identities.values() if i.provider_code == provider_code)


class FakeUserContactRepository:
    def __init__(self) -> None:
        self.contacts: list[UserContact] = []

    async def get_by_value(self, channel: str, value: str):
        return next(
            (c for c in self.contacts
             if c.channel == channel and c.normalized_value == value),
            None,
        )

    async def save(self, contact: UserContact) -> None:
        if await self.get_by_value(contact.channel, contact.normalized_value):
            raise ConflictError("Unable to create account with the supplied details")
        self.contacts.append(contact)


class FakeUow:
    def __init__(self, store: "Store") -> None:
        self.user = store.user
        self.identity_provider = store.identity_provider
        self.user_identity = store.user_identity
        self.user_contact = store.user_contact

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False


class Store:
    def __init__(self) -> None:
        self.user = FakeUserRepository()
        self.identity_provider = FakeIdentityProviderRepository()
        self.user_identity = FakeUserIdentityRepository()
        self.user_contact = FakeUserContactRepository()

    def uow(self) -> FakeUow:
        return FakeUow(self)


class FakeRedis:
    def __init__(self) -> None:
        self.values: dict[str, str] = {}
        self.counters: dict[str, int] = {}

    class _Client:
        def __init__(self, outer: "FakeRedis") -> None:
            self.outer = outer

        async def set(self, key, value, ex=None):
            self.outer.values[key] = value

        async def get(self, key):
            return self.outer.values.get(key)

        async def getdel(self, key):
            return self.outer.values.pop(key, None)

        async def delete(self, key):
            return 1 if self.outer.values.pop(key, None) is not None else 0

        async def incr(self, key):
            self.outer.counters[key] = self.outer.counters.get(key, 0) + 1
            return self.outer.counters[key]

        async def expire(self, key, seconds):
            return True

    @property
    def client(self):
        return self._Client(self)


class FakeRegistrationService:
    """In-memory challenge flow used by third-party registration tests."""

    def __init__(self) -> None:
        self.codes: dict[str, tuple[str, str]] = {}

    async def send_verification_code(self, address, purpose):
        challenge_id = f"challenge-{len(self.codes) + 1}"
        code = f"{len(self.codes) + 1:06d}"
        self.codes[challenge_id] = (address.strip().casefold(), code)
        return {"challenge_id": challenge_id, "expires_in": 600, "resend_after": 60}

    async def verify_verification_code(self, challenge_id, address, verification_code, purpose):
        expected = self.codes.get(challenge_id)
        normalized = address.strip().casefold()
        if not expected or expected != (normalized, verification_code):
            return None
        del self.codes[challenge_id]
        return normalized


class FakeAppConfigService:
    def __init__(
            self,
            enabled: bool = True,
            requirement: str = "none",
    ) -> None:
        self.enabled = enabled
        self.requirement = requirement

    async def get_auth_config(self) -> AuthConfig:
        return AuthConfig(
            third_party_enabled=self.enabled,
            registration_enabled=True,
            third_party_registration_enabled=True,
            email_registration_enabled=True,
            third_party_contact_requirement=self.requirement,
        )


class FakeAdapter:
    code = "github"
    supports_pkce = False

    def __init__(self, profile: ExternalProfile) -> None:
        self.profile = profile
        self.exchanged_codes: list[str] = []

    def build_authorize_url(self, provider, redirect_uri, state, code_challenge=None):
        return f"https://auth.example.com?state={state}"

    async def exchange_code(self, provider, code, redirect_uri, code_verifier=None):
        self.exchanged_codes.append(code)
        return OAuthTokenResult(access_token="token")

    async def fetch_profile(self, provider, token):
        return self.profile

    async def probe(self, provider):
        return 5


@pytest.fixture(autouse=True)
def _enable_flag(monkeypatch):
    monkeypatch.setenv("THIRD_PARTY_LOGIN_ENABLED", "on")


def _profile(**overrides) -> ExternalProfile:
    data = {
        "provider_code": "github",
        "subject": "gh-1",
        "subject_type": SUBJECT_TYPE_PROVIDER,
        "username": "alice",
        "email": "alice@example.com",
        "avatar": "https://avatar",
        "raw_profile": {"id": "gh-1"},
    }
    data.update(overrides)
    return ExternalProfile(**data)


def _provider(code: str = "github", enabled: bool = True) -> IdentityProvider:
    return IdentityProvider(
        code=code, display_name=code.title(), enabled=enabled,
        client_id="cid", client_secret="secret",
    )


def _service(
        store: Store,
        profile: ExternalProfile,
        enabled: bool = True,
        requirement: str = "none",
) -> ThirdPartyLoginService:
    adapter = FakeAdapter(profile)
    return ThirdPartyLoginService(
        uow_factory=store.uow,
        app_config_service=FakeAppConfigService(enabled, requirement),
        redis_client=FakeRedis(),
        provider_resolver=lambda code: adapter if code == adapter.code else None,
        registration_service=FakeRegistrationService(),
    )


def _seed_provider(store: Store, code: str = "github") -> None:
    store.identity_provider.providers[code] = _provider(code)


async def _put_state(service: ThirdPartyLoginService, payload: dict) -> str:
    """写入一次性 state 并返回 state 值"""
    import json
    import secrets
    state = secrets.token_urlsafe(8)
    service._redis().values[f"third_party_login_state:{state}"] = json.dumps(payload)
    return state


@pytest.mark.asyncio
async def test_first_login_creates_active_user_and_binding():
    store = Store()
    _seed_provider(store)
    service = _service(store, _profile())
    state = await _put_state(service, {"intent": "login", "provider_code": "github", "redirect_uri": "http://app/callback"})

    result = await service.complete("github", "auth-code", state)

    assert isinstance(result, ThirdPartyLoginResult)
    assert service._provider_resolver("github").exchanged_codes == ["auth-code"]
    assert result.access_token and result.refresh_token
    user = next(iter(store.user.users.values()))
    assert user.role is UserRole.USER
    assert user.is_active is True
    identity = next(iter(store.user_identity.identities.values()))
    assert identity.user_id == user.id
    assert identity.subject == "gh-1"


@pytest.mark.asyncio
async def test_existing_binding_logs_in_without_creating_user():
    store = Store()
    _seed_provider(store)
    service = _service(store, _profile())
    first_state = await _put_state(service, {"intent": "login", "provider_code": "github", "redirect_uri": "http://app/callback"})
    first = await service.complete("github", "auth-code", first_state)
    user_count = len(store.user.users)

    second_state = await _put_state(service, {"intent": "login", "provider_code": "github", "redirect_uri": "http://app/callback"})
    second = await service.complete("github", "auth-code", second_state)

    assert len(store.user.users) == user_count
    assert isinstance(second, ThirdPartyLoginResult)
    assert second.user.id == first.user.id


@pytest.mark.asyncio
async def test_bind_does_not_create_user_or_issue_token():
    store = Store()
    _seed_provider(store)
    user = User(username="bob", role=UserRole.USER)
    store.user.users[user.id] = user
    service = _service(store, _profile(subject="gh-2", username="bob-gh"))
    state = await _put_state(service, {
        "intent": "bind", "provider_code": "github",
        "redirect_uri": "http://app/callback", "user_id": user.id,
    })

    result = await service.complete("github", "auth-code", state)

    assert isinstance(result, ThirdPartyBindResult)
    assert len(store.user.users) == 1
    identity = next(iter(store.user_identity.identities.values()))
    assert identity.user_id == user.id


@pytest.mark.asyncio
async def test_bind_is_idempotent_for_same_user():
    store = Store()
    _seed_provider(store)
    user = User(username="bob", role=UserRole.USER)
    store.user.users[user.id] = user
    service = _service(store, _profile(subject="gh-3"))
    payload = {
        "intent": "bind", "provider_code": "github",
        "redirect_uri": "http://app/callback", "user_id": user.id,
    }
    await service.complete("github", "auth-code", await _put_state(service, payload))
    await service.complete("github", "auth-code", await _put_state(service, payload))

    assert len(store.user_identity.identities) == 1


@pytest.mark.asyncio
async def test_bind_conflict_when_subject_owned_by_another_user():
    store = Store()
    _seed_provider(store)
    owner = User(username="owner", role=UserRole.USER)
    other = User(username="other", role=UserRole.USER)
    store.user.users[owner.id] = owner
    store.user.users[other.id] = other
    service = _service(store, _profile(subject="gh-4"))
    await service.complete("github", "auth-code", await _put_state(service, {
        "intent": "bind", "provider_code": "github",
        "redirect_uri": "http://app/callback", "user_id": owner.id,
    }))

    with pytest.raises(ConflictError):
        await service.complete("github", "auth-code", await _put_state(service, {
            "intent": "bind", "provider_code": "github",
            "redirect_uri": "http://app/callback", "user_id": other.id,
        }))


@pytest.mark.asyncio
async def test_invalid_state_does_not_create_user():
    store = Store()
    _seed_provider(store)
    service = _service(store, _profile())

    with pytest.raises(BadRequestError):
        await service.complete("github", "auth-code", "missing-state")

    assert store.user.users == {}


@pytest.mark.asyncio
async def test_disabled_user_cannot_login():
    store = Store()
    _seed_provider(store)
    user = User(username="bob", role=UserRole.USER, is_active=False)
    store.user.users[user.id] = user
    store.user_identity.identities["id-1"] = UserIdentity(
        id="id-1", user_id=user.id, provider_code="github",
        subject="gh-1", subject_type=SUBJECT_TYPE_PROVIDER,
    )
    service = _service(store, _profile())

    with pytest.raises(ForbiddenError):
        await service.complete("github", "auth-code", await _put_state(service, {
            "intent": "login", "provider_code": "github", "redirect_uri": "http://app/callback",
        }))


@pytest.mark.asyncio
async def test_unbind_rejects_last_login_method():
    store = Store()
    _seed_provider(store)
    user = User(username="bob", role=UserRole.USER, hashed_password="", sso_user_id=None)
    store.user.users[user.id] = user
    identity = UserIdentity(
        id="id-1", user_id=user.id, provider_code="github",
        subject="gh-1", subject_type=SUBJECT_TYPE_PROVIDER,
    )
    store.user_identity.identities[identity.id] = identity
    service = _service(store, _profile())

    with pytest.raises(ForbiddenError):
        await service.unbind(user.id, identity.id)


@pytest.mark.asyncio
async def test_unbind_succeeds_when_other_method_exists():
    store = Store()
    _seed_provider(store)
    user = User(username="bob", role=UserRole.USER, hashed_password="hash")
    store.user.users[user.id] = user
    identity = UserIdentity(
        id="id-1", user_id=user.id, provider_code="github",
        subject="gh-1", subject_type=SUBJECT_TYPE_PROVIDER,
    )
    store.user_identity.identities[identity.id] = identity
    service = _service(store, _profile())

    await service.unbind(user.id, identity.id)

    assert store.user_identity.identities == {}


@pytest.mark.asyncio
async def test_unbind_rejects_binding_of_other_user():
    store = Store()
    _seed_provider(store)
    user = User(username="bob", role=UserRole.USER, hashed_password="hash")
    other = User(username="other", role=UserRole.USER, hashed_password="hash")
    store.user.users[user.id] = user
    store.user.users[other.id] = other
    identity = UserIdentity(
        id="id-1", user_id=other.id, provider_code="github",
        subject="gh-1", subject_type=SUBJECT_TYPE_PROVIDER,
    )
    store.user_identity.identities[identity.id] = identity
    service = _service(store, _profile())

    with pytest.raises(NotFoundError):
        await service.unbind(user.id, identity.id)


@pytest.mark.asyncio
async def test_wechat_openid_upgrades_to_unionid_in_place():
    store = Store()
    store.identity_provider.providers["github"] = _provider("github")
    user = User(username="bob", role=UserRole.USER)
    store.user.users[user.id] = user
    store.user_identity.identities["id-1"] = UserIdentity(
        id="id-1", user_id=user.id, provider_code="github",
        subject="openid-1", subject_type=SUBJECT_TYPE_OPENID,
        raw_profile={"openid": "openid-1"},
    )
    profile = _profile(
        subject="unionid-1", subject_type=SUBJECT_TYPE_UNIONID,
        raw_profile={"openid": "openid-1", "unionid": "unionid-1"},
    )
    service = _service(store, profile)

    result = await service.complete("github", "auth-code", await _put_state(service, {
        "intent": "login", "provider_code": "github", "redirect_uri": "http://app/callback",
    }))

    assert isinstance(result, ThirdPartyLoginResult)
    assert len(store.user_identity.identities) == 1
    upgraded = next(iter(store.user_identity.identities.values()))
    assert upgraded.subject == "unionid-1"
    assert upgraded.subject_type == SUBJECT_TYPE_UNIONID


@pytest.mark.asyncio
async def test_user_side_disabled_returns_not_found():
    store = Store()
    _seed_provider(store)
    service = _service(store, _profile(), enabled=False)

    with pytest.raises(NotFoundError):
        await service.list_bindings("user-1")


@pytest.mark.asyncio
async def test_authorize_bind_requires_user_id():
    store = Store()
    _seed_provider(store)
    service = _service(store, _profile())

    with pytest.raises(BadRequestError):
        await service.build_authorize("github", ThirdPartyIntent.BIND, None)


@pytest.mark.asyncio
async def test_first_login_with_email_requirement_returns_pending_without_user():
    store = Store()
    _seed_provider(store)
    service = _service(store, _profile(), requirement="email")

    result = await service.complete("github", "auth-code", await _put_state(service, {
        "intent": "login", "provider_code": "github", "redirect_uri": "http://app/callback",
    }))

    assert isinstance(result, ThirdPartyRegistrationRequiredResult)
    assert result.contact_requirement == "email"
    assert store.user.users == {}
    assert store.user_identity.identities == {}
    assert any(key.startswith("third_party_pending_registration:")
               for key in service._redis().values)


@pytest.mark.asyncio
async def test_complete_registration_creates_user_contact_and_identity():
    store = Store()
    _seed_provider(store)
    service = _service(store, _profile(), requirement="email")
    pending = await service.complete("github", "auth-code", await _put_state(service, {
        "intent": "login", "provider_code": "github", "redirect_uri": "http://app/callback",
    }))
    challenge = await service.request_registration_challenge(
        pending.pending_token, "email", "Alice@Example.com",
    )
    code = service._registration_service.codes[challenge["challenge_id"]][1]

    result = await service.complete_registration(
        pending.pending_token,
        challenge["challenge_id"],
        "alice@example.com",
        code,
        "alice",
        "correct horse battery",
    )

    assert isinstance(result, ThirdPartyLoginResult)
    assert result.access_token and result.refresh_token
    user = next(iter(store.user.users.values()))
    assert user.role is UserRole.USER
    assert user.email == "alice@example.com"
    assert user.hashed_password
    assert [(c.channel, c.normalized_value) for c in store.user_contact.contacts] == [
        ("email", "alice@example.com"),
    ]
    identity = next(iter(store.user_identity.identities.values()))
    assert identity.user_id == user.id
    assert not any(key.startswith("third_party_pending_registration:")
                   for key in service._redis().values)


@pytest.mark.asyncio
async def test_complete_registration_rejects_wrong_code_without_creating_anything():
    store = Store()
    _seed_provider(store)
    service = _service(store, _profile(), requirement="email")
    pending = await service.complete("github", "auth-code", await _put_state(service, {
        "intent": "login", "provider_code": "github", "redirect_uri": "http://app/callback",
    }))
    challenge = await service.request_registration_challenge(
        pending.pending_token, "email", "alice@example.com",
    )

    with pytest.raises(BadRequestError):
        await service.complete_registration(
            pending.pending_token,
            challenge["challenge_id"],
            "alice@example.com",
            "999999",
            "alice",
            "correct horse battery",
        )

    assert store.user.users == {}
    assert store.user_contact.contacts == []
    assert store.user_identity.identities == {}


@pytest.mark.asyncio
async def test_complete_registration_rejects_taken_contact_generically():
    store = Store()
    _seed_provider(store)
    service = _service(store, _profile(), requirement="email")
    pending = await service.complete("github", "auth-code", await _put_state(service, {
        "intent": "login", "provider_code": "github", "redirect_uri": "http://app/callback",
    }))
    challenge = await service.request_registration_challenge(
        pending.pending_token, "email", "alice@example.com",
    )
    code = service._registration_service.codes[challenge["challenge_id"]][1]
    store.user_contact.contacts.append(UserContact(
        user_id="existing-user",
        channel="email",
        normalized_value="alice@example.com",
        verified_at=datetime.now(),
    ))

    with pytest.raises(ConflictError):
        await service.complete_registration(
            pending.pending_token,
            challenge["challenge_id"],
            "alice@example.com",
            code,
            "alice",
            "correct horse battery",
        )

    assert store.user.users == {}
    assert store.user_identity.identities == {}


@pytest.mark.asyncio
async def test_phone_only_requirement_stays_unavailable():
    store = Store()
    _seed_provider(store)
    service = _service(store, _profile(), requirement="phone")

    with pytest.raises(BadRequestError):
        await service.complete("github", "auth-code", await _put_state(service, {
            "intent": "login", "provider_code": "github", "redirect_uri": "http://app/callback",
        }))
