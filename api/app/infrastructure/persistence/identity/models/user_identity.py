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

"""用户第三方绑定 ORM 模型"""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.persistence.base import Base

if TYPE_CHECKING:
    from app.domain.identity.models.third_party import UserIdentity


class UserIdentityModel(Base):
    """用户↔第三方主体绑定表

    唯一约束：
    - `(provider_code, subject_type, subject)`：一个第三方主体只能绑定一个本地用户
    - `(user_id, provider_code)`：每个用户在每个平台仅一条绑定

    用户删除时绑定随外键级联删除。
    """
    __tablename__ = "user_identities"
    __table_args__ = (
        UniqueConstraint(
            "provider_code", "subject_type", "subject",
            name="uq_user_identities_subject",
        ),
        UniqueConstraint(
            "user_id", "provider_code",
            name="uq_user_identities_user_provider",
        ),
        {"comment": "用户第三方账号绑定表"},
    )

    id: Mapped[str] = mapped_column(
        String(36), nullable=False, primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    user_id: Mapped[str] = mapped_column(
        String(255),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    provider_code: Mapped[str] = mapped_column(String(32), nullable=False)
    subject: Mapped[str] = mapped_column(String(255), nullable=False)
    subject_type: Mapped[str] = mapped_column(String(24), nullable=False)
    username: Mapped[str | None] = mapped_column(String(255), nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    avatar: Mapped[str | None] = mapped_column(String(512), nullable=True)
    raw_profile: Mapped[Any] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb"),
    )
    bound_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP(0)"),
    )
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    @classmethod
    def from_domain(cls, identity: "UserIdentity") -> "UserIdentityModel":
        """从领域模型构建

        Args:
            identity: 绑定关系
        """
        return cls(
            id=identity.id,
            user_id=identity.user_id,
            provider_code=identity.provider_code,
            subject=identity.subject,
            subject_type=identity.subject_type,
            username=identity.username,
            email=identity.email,
            avatar=identity.avatar,
            raw_profile=identity.raw_profile or {},
            bound_at=identity.bound_at or datetime.now(),
            last_login_at=identity.last_login_at,
        )

    def to_domain(self) -> "UserIdentity":
        """转换为领域模型"""
        from app.domain.identity.models.third_party import UserIdentity
        return UserIdentity(
            id=self.id,
            user_id=self.user_id,
            provider_code=self.provider_code,
            subject=self.subject,
            subject_type=self.subject_type,
            username=self.username,
            email=self.email,
            avatar=self.avatar,
            raw_profile=self.raw_profile or {},
            bound_at=self.bound_at,
            last_login_at=self.last_login_at,
        )
