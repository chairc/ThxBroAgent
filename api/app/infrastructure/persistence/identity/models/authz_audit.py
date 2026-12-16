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

"""授权审计 ORM 模型。

表为 append-only：应用层只追加与查询，不提供 UPDATE / DELETE。
"""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, String, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.persistence.base import Base


class AuthzAuditEventModel(Base):
    """授权审计事件表"""

    __tablename__ = "authz_audit_events"
    __table_args__ = ({"comment": "授权审计事件（append-only）"},)

    id: Mapped[str] = mapped_column(
        String(36), nullable=False, primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    scope: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    org_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    actor_user_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    actor_role: Mapped[str] = mapped_column(String(32), nullable=False)
    action: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    target_type: Mapped[str] = mapped_column(String(32), nullable=False)
    target_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    target_user_id: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    detail: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP(0)"), index=True,
    )

    def to_domain(self) -> "AuthzAuditEvent":
        """转换为审计领域模型"""
        from app.domain.identity.models.authz_audit import AuthzAuditEvent
        return AuthzAuditEvent(
            id=self.id,
            scope=self.scope,
            org_id=self.org_id,
            actor_user_id=self.actor_user_id,
            actor_role=self.actor_role,
            action=self.action,
            target_type=self.target_type,
            target_id=self.target_id,
            target_user_id=self.target_user_id,
            detail=self.detail or {},
            occurred_at=self.occurred_at,
        )
