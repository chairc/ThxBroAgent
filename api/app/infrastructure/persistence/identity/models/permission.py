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

"""权限码 ORM 模型

权限是"动作许可"的最小单位，编码为 `<resource>.<action>`；
角色通过 `role_permissions` 组合权限（见 models/role.py）。
"""
from __future__ import annotations

from sqlalchemy import Boolean, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.persistence.base import Base


class PermissionModel(Base):
    """权限码表"""
    __tablename__ = "permissions"
    __table_args__ = ({"comment": "权限码表"},)

    code: Mapped[str] = mapped_column(String(128), nullable=False, primary_key=True)
    resource: Mapped[str] = mapped_column(String(64), nullable=False)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("''"),
    )
    is_builtin: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true"),
    )

    def to_domain(self) -> "Permission":
        """转换为权限码领域模型"""
        from app.domain.identity.models.permission import Permission
        return Permission(
            code=self.code,
            resource=self.resource,
            action=self.action,
            category=self.category,
            name=self.name,
            description=self.description or "",
            is_builtin=self.is_builtin,
        )
