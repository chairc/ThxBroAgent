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

"""第三方登录平台配置管理服务单元测试。"""
import pytest

from app.application.admin.services.identity_provider_admin_service import (
    IdentityProviderAdminService,
)
from app.application.errors.exceptions import BadRequestError, ConflictError, NotFoundError
from app.domain.identity.models.third_party import IdentityProvider


class FakeIdentityProviderRepository:
    def __init__(self) -> None:
        self.providers: dict[str, IdentityProvider] = {}

    async def get_all(self):
        return [p.model_copy(deep=True) for p in self.providers.values()]

    async def get_by_code(self, code: str):
        for provider in self.providers.values():
            if provider.code == code:
                return provider.model_copy(deep=True)
        return None

    async def get_by_id(self, provider_id: str):
        provider = self.providers.get(provider_id)
        return provider.model_copy(deep=True) if provider else None

    async def save(self, provider: IdentityProvider) -> None:
        existing = self.providers.get(provider.id)
        if existing and not provider.client_secret:
            provider.client_secret = existing.client_secret
        self.providers[provider.id] = provider

    async def delete(self, provider_id: str) -> None:
        self.providers.pop(provider_id, None)


class FakeUserIdentityRepository:
    def __init__(self) -> None:
        self.counts: dict[str, int] = {}

    async def count_by_provider(self, provider_code: str) -> int:
        return self.counts.get(provider_code, 0)


class FakeUow:
    def __init__(self, store: "Store") -> None:
        self.identity_provider = store.providers
        self.user_identity = store.identities

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False


class Store:
    def __init__(self) -> None:
        self.providers = FakeIdentityProviderRepository()
        self.identities = FakeUserIdentityRepository()

    def uow(self) -> FakeUow:
        return FakeUow(self)


class FakeAdapter:
    code = "github"

    async def probe(self, provider):
        return 12


class FailingAdapter:
    code = "github"

    async def probe(self, provider):
        raise ValueError("unreachable")


def _service(store: Store, adapter=None) -> IdentityProviderAdminService:
    adapter = adapter or FakeAdapter()
    return IdentityProviderAdminService(
        uow_factory=store.uow,
        provider_resolver=lambda code: adapter if code == "github" else None,
        supported_codes=lambda: ["github", "wechat"],
    )


_CREATE = {
    "code": "github",
    "display_name": "GitHub",
    "enabled": True,
    "sort_order": 1,
    "icon_url": None,
    "client_id": "cid",
    "client_secret": "very-secret",
}


@pytest.mark.asyncio
async def test_create_never_returns_plaintext_secret():
    store = Store()
    view = await _service(store).create_provider(_CREATE)

    assert view["has_secret"] is True
    assert "very-secret" not in str(view)
    assert set(view.keys()) == {
        "id", "code", "display_name", "enabled", "sort_order", "icon_url",
        "client_id", "has_secret", "created_at", "updated_at",
    }


@pytest.mark.asyncio
async def test_create_rejects_unsupported_code_and_duplicate():
    store = Store()
    service = _service(store)
    with pytest.raises(BadRequestError):
        await service.create_provider({**_CREATE, "code": "gitlab"})

    await service.create_provider(_CREATE)
    with pytest.raises(ConflictError):
        await service.create_provider(_CREATE)


@pytest.mark.asyncio
async def test_update_with_empty_secret_keeps_original():
    store = Store()
    service = _service(store)
    created = await service.create_provider(_CREATE)

    view = await service.update_provider(created["id"], {
        "display_name": "GitHub Login",
        "enabled": False,
        "sort_order": 2,
        "client_id": "cid-2",
        "client_secret": "",
    })

    assert view["has_secret"] is True
    assert view["display_name"] == "GitHub Login"
    stored = store.providers.providers[created["id"]]
    assert stored.client_secret == "very-secret"


@pytest.mark.asyncio
async def test_delete_is_blocked_when_bindings_exist():
    store = Store()
    service = _service(store)
    created = await service.create_provider(_CREATE)
    store.identities.counts["github"] = 1

    with pytest.raises(ConflictError):
        await service.delete_provider(created["id"])


@pytest.mark.asyncio
async def test_delete_without_bindings_succeeds():
    store = Store()
    service = _service(store)
    created = await service.create_provider(_CREATE)

    await service.delete_provider(created["id"])

    assert store.providers.providers == {}


@pytest.mark.asyncio
async def test_test_provider_reports_reachable_and_unreachable():
    store = Store()
    created = await _service(store).create_provider(_CREATE)

    ok = await _service(store).test_provider(created["id"])
    assert ok == {"reachable": True, "latency_ms": 12, "message": "OK"}

    failed = await _service(store, FailingAdapter()).test_provider(created["id"])
    assert failed["reachable"] is False


@pytest.mark.asyncio
async def test_missing_provider_raises_not_found():
    store = Store()
    with pytest.raises(NotFoundError):
        await _service(store).update_provider("missing", {
            "display_name": "x", "enabled": False, "sort_order": 0,
            "client_id": "cid", "client_secret": "",
        })
