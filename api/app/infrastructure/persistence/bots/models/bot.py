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

"""Bot 注册表 ORM 模型（U1）

身份与传输分离：
- `bots` 是产品身份（owner/可见性/启停/绑定）
- `bot_versions` 是不可变配置快照（U2 起承载人设/工具/预算）
- `bot_acl` 是显式授权（承载 team 可见性语义）
远端传输仍由 `a2a_servers` 承载，本模块不修改其语义。
"""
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


class BotModel(Base):
    """Bot 身份表"""

    __tablename__ = "bots"
    __table_args__ = (
        UniqueConstraint("slug", name="uq_bots_slug"),
        UniqueConstraint("a2a_server_id", name="uq_bots_a2a_server_id"),
        {"comment": "Bot 注册表身份表"},
    )

    id: Mapped[str] = mapped_column(String(36), nullable=False, primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("''"),
    )
    avatar_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # None=平台/系统所有(legacy 系统 A2A 连接无 owner), 非空=用户所有
    owner_user_id: Mapped[Optional[str]] = mapped_column(
        String(255), ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True, index=True,
    )
    transport: Mapped[str] = mapped_column(String(16), nullable=False)
    a2a_server_id: Mapped[Optional[str]] = mapped_column(
        String(255), ForeignKey("a2a_servers.id", ondelete="RESTRICT"),
        nullable=True,
    )
    visibility: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'private'"),
    )
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'draft'"), index=True,
    )
    active_version_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    capabilities: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb"),
    )
    metadata_: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSONB, nullable=False, server_default=text("'{}'::jsonb"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP(0)"),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP(0)"),
        onupdate=datetime.now,
    )


class BotVersionModel(Base):
    """Bot 版本表（published 后不可变）"""

    __tablename__ = "bot_versions"
    __table_args__ = (
        UniqueConstraint("bot_id", "version_no", name="uq_bot_versions_bot_no"),
        {"comment": "Bot 版本配置快照表"},
    )

    id: Mapped[str] = mapped_column(String(36), nullable=False, primary_key=True)
    bot_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("bots.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'draft'"),
    )
    config: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb"),
    )
    card_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb"),
    )
    rollout_percent: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0"),
    )
    created_by: Mapped[str] = mapped_column(
        String(255), nullable=False, server_default=text("''"),
    )
    published_by: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    published_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP(0)"),
    )


class BotAclModel(Base):
    """Bot 显式授权表"""

    __tablename__ = "bot_acl"
    __table_args__ = (
        UniqueConstraint(
            "bot_id", "subject_type", "subject_id", "permission",
            name="uq_bot_acl_grant",
        ),
        {"comment": "Bot 显式授权表"},
    )

    id: Mapped[str] = mapped_column(String(36), nullable=False, primary_key=True)
    bot_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("bots.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    subject_type: Mapped[str] = mapped_column(String(16), nullable=False)
    subject_id: Mapped[str] = mapped_column(String(255), nullable=False)
    permission: Mapped[str] = mapped_column(String(16), nullable=False)
    created_by: Mapped[str] = mapped_column(
        String(255), nullable=False, server_default=text("''"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP(0)"),
    )


class SessionBotMemberModel(Base):
    """会话 Bot 成员表（U2 1v1 单成员；U4 群聊复用）"""

    __tablename__ = "session_bot_members"
    __table_args__ = (
        UniqueConstraint(
            "session_id", "bot_id", name="uq_session_bot_members_pair",
        ),
        {"comment": "会话 Bot 成员表"},
    )

    id: Mapped[str] = mapped_column(String(36), nullable=False, primary_key=True)
    session_id: Mapped[str] = mapped_column(
        String(255), ForeignKey("sessions.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    bot_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("bots.id", ondelete="RESTRICT"),
        nullable=False, index=True,
    )
    bot_version_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    role: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'member'"),
    )
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'active'"),
    )
    added_by: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    joined_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP(0)"),
    )
