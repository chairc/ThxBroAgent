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

"""第三方登录 ORM 模型映射与约束单元测试。"""
from app.domain.identity.models.third_party import (
    SUBJECT_TYPE_PROVIDER,
    IdentityProvider,
    UserIdentity,
)
from app.infrastructure.persistence.identity.models.identity_provider import IdentityProviderModel
from app.infrastructure.persistence.identity.models.user_identity import UserIdentityModel


def test_user_identity_model_round_trip():
    identity = UserIdentity(
        user_id="user-1",
        provider_code="github",
        subject="42",
        subject_type=SUBJECT_TYPE_PROVIDER,
        username="alice",
        email="alice@example.com",
        avatar="https://avatar",
        raw_profile={"id": "42"},
    )
    model = UserIdentityModel.from_domain(identity)
    restored = model.to_domain()

    assert restored.user_id == "user-1"
    assert restored.provider_code == "github"
    assert restored.subject == "42"
    assert restored.raw_profile == {"id": "42"}


def test_user_identity_unique_constraints_declared():
    names = {c.name for c in UserIdentityModel.__table__.constraints if c.name}
    assert "uq_user_identities_subject" in names
    assert "uq_user_identities_user_provider" in names


def test_identity_provider_model_excludes_secret_from_dump():
    provider = IdentityProvider(
        code="github", display_name="GitHub", client_id="cid", client_secret="secret",
    )
    dumped = provider.model_dump()
    assert "client_secret" not in dumped
    assert dumped["code"] == "github"


def test_identity_provider_model_round_trip():
    model = IdentityProviderModel(
        id="provider-1", code="wechat", display_name="WeChat", enabled=False,
        sort_order=2, icon_url=None, client_id="appid",
        client_secret_cipher="enc:v1:key:token",
    )
    provider = model.to_domain(client_secret="plain")

    assert provider.code == "wechat"
    assert provider.client_secret == "plain"
    assert provider.enabled is False
