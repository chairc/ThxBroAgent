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

"""第三方平台配置 ORM 模型"""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, Integer, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.persistence.base import Base

if TYPE_CHECKING:
    from app.domain.identity.models.third_party import IdentityProvider


class IdentityProviderModel(Base):
    """第三方平台配置表

    secret 以 `CredentialCipher` 密文落库，仅在仓储边界解密。
    """
    __tablename__ = "identity_providers"
    __table_args__ = (
        UniqueConstraint("code", name="uq_identity_providers_code"),
        {"comment": "第三方登录平台配置表"},
    )

    id: Mapped[str] = mapped_column(
        String(36), nullable=False, primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    display_name: Mapped[str] = mapped_column(String(64), nullable=False)
    enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false"),
    )
    sort_order: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0"),
    )
    icon_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    client_id: Mapped[str] = mapped_column(String(255), nullable=False)
    client_secret_cipher: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP(0)"),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False,
        onupdate=datetime.now,
        server_default=text("CURRENT_TIMESTAMP(0)"),
    )

    def to_domain(self, client_secret: str | None) -> "IdentityProvider":
        """转换为领域模型

        Args:
            client_secret: 已解密的 ClientSecret 明文
        """
        from app.domain.identity.models.third_party import IdentityProvider
        return IdentityProvider(
            id=self.id,
            code=self.code,
            display_name=self.display_name,
            enabled=self.enabled,
            sort_order=self.sort_order,
            icon_url=self.icon_url,
            client_id=self.client_id,
            client_secret=client_secret,
            created_at=self.created_at,
            updated_at=self.updated_at,
        )
