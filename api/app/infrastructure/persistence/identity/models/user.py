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

"""用户ORM模型"""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import String, Boolean, DateTime, Integer, ForeignKey, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.persistence.base import Base

if TYPE_CHECKING:
    # 仅类型检查期导入，避免运行时循环依赖与未使用导入告警
    from app.domain.identity.models.user import User


class UserModel(Base):
    """用户ORM模型"""
    __tablename__ = "users"
    __table_args__ = (
        {"comment": "用户表"},
    )

    id: Mapped[str] = mapped_column(
        String(255), nullable=False, primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    username: Mapped[str] = mapped_column(
        String(255), nullable=False, unique=True, index=True,
    )
    phone: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("''"), index=True,
    )
    hashed_password: Mapped[str] = mapped_column(
        String(255), nullable=False, server_default=text("''"),
    )
    role: Mapped[str] = mapped_column(
        String(50), nullable=False, server_default=text("'user'"),
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true"),
    )
    auth_version: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0"),
    )
    # 授权快照版本：仅由 bump_authz_version 原子递增，save 不覆写
    authz_version: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("1"),
    )
    deletion_requested_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    deletion_due_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    deletion_original_active: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    deletion_cleanup_claimed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    deletion_cleanup_attempts: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0"),
    )
    # SSO集成字段: OIDC统一身份认证返回的用户信息
    sso_user_id: Mapped[str | None] = mapped_column(
        String(255), nullable=True, index=True,
    )
    display_name: Mapped[str | None] = mapped_column(
        String(255), nullable=True,
    )
    avatar: Mapped[str | None] = mapped_column(
        String(512), nullable=True,
    )
    email: Mapped[str | None] = mapped_column(
        String(255), nullable=True,
    )
    # 助理风格与人设设置(JSONB覆盖项, 缺键按默认值回落)
    assistant_style: Mapped[Any] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb"), default=dict,
    )
    active_org_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False,
        onupdate=datetime.now,
        server_default=text("CURRENT_TIMESTAMP(0)"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False,
        server_default=text("CURRENT_TIMESTAMP(0)"),
    )

    @classmethod
    def from_domain(cls, user: "User") -> "UserModel":
        """从领域模型构建

        Args:
            user: 用户对象
        """
        return cls(
            id=user.id,
            username=user.username,
            phone=user.phone,
            hashed_password=user.hashed_password or "",
            role=user.role.value if isinstance(user.role, str) is False else user.role,
            is_active=user.is_active,
            auth_version=user.auth_version,
            deletion_requested_at=user.deletion_requested_at,
            deletion_due_at=user.deletion_due_at,
            deletion_original_active=user.deletion_original_active,
            deletion_cleanup_claimed_at=user.deletion_cleanup_claimed_at,
            deletion_cleanup_attempts=user.deletion_cleanup_attempts,
            sso_user_id=user.sso_user_id,
            display_name=user.display_name,
            avatar=user.avatar,
            email=user.email,
            assistant_style=user.assistant_style or {},
            active_org_id=user.active_org_id,
            updated_at=user.updated_at,
            created_at=user.created_at,
        )

    def to_domain(self) -> "User":
        """转换为领域模型
        """
        from app.domain.identity.models.user import User, UserRole
        return User(
            id=self.id,
            username=self.username,
            phone=self.phone,
            hashed_password=self.hashed_password,
            role=UserRole(self.role),
            is_active=self.is_active,
            auth_version=self.auth_version,
            authz_version=self.authz_version,
            deletion_requested_at=self.deletion_requested_at,
            deletion_due_at=self.deletion_due_at,
            deletion_original_active=self.deletion_original_active,
            deletion_cleanup_claimed_at=self.deletion_cleanup_claimed_at,
            deletion_cleanup_attempts=self.deletion_cleanup_attempts,
            sso_user_id=self.sso_user_id,
            display_name=self.display_name,
            avatar=self.avatar,
            email=self.email,
            assistant_style=self.assistant_style or {},
            active_org_id=self.active_org_id,
            updated_at=self.updated_at,
            created_at=self.created_at,
        )
