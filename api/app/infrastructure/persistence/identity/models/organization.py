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

"""组织与组织成员 ORM 模型

组织是权限边界：成员身份记录在 `organization_members`，
组织内角色授予记录在 `user_roles`（见 models/role.py），两表不冗余同一事实。
"""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.persistence.base import Base


class OrganizationModel(Base):
    """组织表"""
    __tablename__ = "organizations"
    __table_args__ = (
        UniqueConstraint("slug", name="uq_organizations_slug"),
        {"comment": "组织表"},
    )

    id: Mapped[str] = mapped_column(
        String(36), nullable=False, primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    slug: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("''"),
    )
    owner_user_id: Mapped[str] = mapped_column(
        String(255), ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False, index=True,
    )
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'active'"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP(0)"),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False,
        onupdate=datetime.now,
        server_default=text("CURRENT_TIMESTAMP(0)"),
    )

    def to_domain(self) -> "Organization":
        """转换为组织领域模型"""
        from app.domain.identity.models.organization import (
            Organization,
            OrganizationStatus,
        )
        return Organization(
            id=self.id,
            slug=self.slug,
            name=self.name,
            description=self.description or "",
            owner_user_id=self.owner_user_id,
            status=OrganizationStatus(self.status),
            created_at=self.created_at,
            updated_at=self.updated_at,
        )


class OrganizationMemberModel(Base):
    """组织成员表

    仅表达成员身份与状态；组织内角色由 `user_roles` 承载，
    避免成员表与角色授予表出现两处真相。
    """
    __tablename__ = "organization_members"
    __table_args__ = (
        UniqueConstraint("org_id", "user_id", name="uq_organization_members_org_user"),
        {"comment": "组织成员表"},
    )

    id: Mapped[str] = mapped_column(
        String(36), nullable=False, primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    org_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    user_id: Mapped[str] = mapped_column(
        String(255), ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'active'"),
    )
    invited_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    joined_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP(0)"),
    )

    def to_domain(self) -> "OrganizationMember":
        """转换为组织成员领域模型"""
        from app.domain.identity.models.organization import (
            OrganizationMember,
            OrganizationMemberStatus,
        )
        return OrganizationMember(
            id=self.id,
            org_id=self.org_id,
            user_id=self.user_id,
            status=OrganizationMemberStatus(self.status),
            invited_by=self.invited_by,
            joined_at=self.joined_at,
        )
