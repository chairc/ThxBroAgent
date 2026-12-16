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

"""角色、角色权限与用户角色授予 ORM 模型

角色是权限的集合；`user_roles` 是授予的唯一权威源：
- `org_id` 为空 = 平台级授予
- `org_id` 非空 = 某组织内授予（同一用户在不同组织可有不同角色）
"""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.persistence.base import Base


class RoleModel(Base):
    """角色表（系统内置角色 org_id 为空）"""
    __tablename__ = "roles"
    __table_args__ = (
        Index(
            "ux_roles_system_scope_key", "scope", "key", unique=True,
            postgresql_where=text("org_id IS NULL"),
        ),
        Index(
            "ux_roles_org_key", "org_id", "key", unique=True,
            postgresql_where=text("org_id IS NOT NULL"),
        ),
        {"comment": "角色表"},
    )

    id: Mapped[str] = mapped_column(
        String(36), nullable=False, primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    org_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=True, index=True,
    )
    key: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("''"),
    )
    is_system: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false"),
    )
    # 角色作用域: platform=平台身份(users.role 的可读记录), organization=组织角色与模板
    scope: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'organization'"), index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP(0)"),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False,
        onupdate=datetime.now,
        server_default=text("CURRENT_TIMESTAMP(0)"),
    )

    def to_domain(self, permission_codes: list[str] | None = None) -> "Role":
        """转换为角色领域模型

        Args:
            permission_codes: 角色权限码（权限单独查询后回填）
        """
        from app.domain.identity.models.role import Role
        return Role(
            id=self.id,
            org_id=self.org_id,
            key=self.key,
            name=self.name,
            description=self.description or "",
            is_system=self.is_system,
            scope=self.scope,
            permission_codes=list(permission_codes or []),
            created_at=self.created_at,
            updated_at=self.updated_at,
        )


class RolePermissionModel(Base):
    """角色-权限映射表"""
    __tablename__ = "role_permissions"
    __table_args__ = ({"comment": "角色权限映射表"},)

    role_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("roles.id", ondelete="CASCADE"),
        nullable=False, primary_key=True,
    )
    permission_code: Mapped[str] = mapped_column(
        String(128), ForeignKey("permissions.code", ondelete="CASCADE"),
        nullable=False, primary_key=True,
    )


class UserRoleModel(Base):
    """用户角色授予表（唯一权威源）"""
    __tablename__ = "user_roles"
    __table_args__ = (
        Index(
            "ux_user_roles_platform", "user_id", "role_id", unique=True,
            postgresql_where=text("org_id IS NULL"),
        ),
        Index(
            "ux_user_roles_org", "user_id", "role_id", "org_id", unique=True,
            postgresql_where=text("org_id IS NOT NULL"),
        ),
        {"comment": "用户角色授予表"},
    )

    id: Mapped[str] = mapped_column(
        String(36), nullable=False, primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    user_id: Mapped[str] = mapped_column(
        String(255), ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    role_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("roles.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    org_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=True, index=True,
    )
    granted_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    granted_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP(0)"),
    )

    def to_domain(self) -> "UserRoleGrant":
        """转换为用户角色授予领域模型"""
        from app.domain.identity.models.role import UserRoleGrant
        return UserRoleGrant(
            id=self.id,
            user_id=self.user_id,
            role_id=self.role_id,
            org_id=self.org_id,
            granted_by=self.granted_by,
            granted_at=self.granted_at,
        )
