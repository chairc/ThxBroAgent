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

"""A2A 入站 ORM 模型（U5）"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.persistence.base import Base


class A2AInboundClientModel(Base):
    """入站凭证表（只存 SHA-256 哈希）"""

    __tablename__ = "a2a_inbound_clients"
    __table_args__ = (
        UniqueConstraint("key_id", name="uq_a2a_inbound_clients_key_id"),
        {"comment": "A2A 入站调用凭证表（只存哈希）"},
    )

    id: Mapped[str] = mapped_column(String(36), nullable=False, primary_key=True)
    bot_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("bots.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    name: Mapped[str] = mapped_column(
        String(128), nullable=False, server_default=text("''"),
    )
    scheme: Mapped[str] = mapped_column(String(16), nullable=False)
    key_id: Mapped[str] = mapped_column(String(64), nullable=False)
    secret_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'active'"), index=True,
    )
    created_by: Mapped[str] = mapped_column(
        String(255), nullable=False, server_default=text("''"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP(0)"),
    )
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    last_used_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


class A2AInboundTaskModel(Base):
    """入站异步任务表（幂等键 + 显式终态）"""

    __tablename__ = "a2a_inbound_tasks"
    __table_args__ = (
        UniqueConstraint(
            "bot_id", "client_id", "client_message_id",
            name="uq_a2a_inbound_tasks_idempotency",
        ),
        {"comment": "A2A 入站异步任务表"},
    )

    id: Mapped[str] = mapped_column(String(36), nullable=False, primary_key=True)
    bot_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("bots.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    bot_version_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    client_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("a2a_inbound_clients.id", ondelete="RESTRICT"),
        nullable=False, index=True,
    )
    client_message_id: Mapped[str] = mapped_column(String(128), nullable=False)
    session_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'queued'"), index=True,
    )
    request: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb"),
    )
    result_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    error_code: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    timeout_seconds: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("300"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP(0)"),
        index=True,
    )
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    # U6 租约：执行权持有者与到期时间；租约过期可被其他副本条件接管
    claimed_by: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    lease_expires_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime, nullable=True,
    )
