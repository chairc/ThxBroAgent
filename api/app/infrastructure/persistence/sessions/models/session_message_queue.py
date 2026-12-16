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

"""会话排队消息 ORM 模型

P1-3: 会话活跃轮次期间到达的用户消息持久化于此, 由后台派发按 FIFO 执行。
唯一执行权由 `claim_next` 的原子 UPDATE 授予, 不依赖 Redis 锁。
"""
import uuid
from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy import (
    BigInteger,
    DateTime,
    Identity,
    Index,
    Integer,
    PrimaryKeyConstraint,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.persistence.base import Base
from app.core.timeutil import utc_now


class SessionMessageQueueModel(Base):
    """排队消息表"""

    __tablename__ = "session_message_queue"
    __table_args__ = (
        PrimaryKeyConstraint("id", name="pk_session_message_queue_id"),
        Index("ix_smq_dispatch", "status", "available_at", "seq"),
        Index("ix_smq_session", "session_id", "status", "seq"),
        Index("ix_smq_user", "user_id", "status"),
        Index("ix_smq_claim", "status", "claim_expires_at"),
    )

    id: Mapped[str] = mapped_column(
        String(64), nullable=False, primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    seq: Mapped[int] = mapped_column(
        BigInteger, Identity(always=True), nullable=False,
    )  # 全局单调序号(GENERATED ALWAYS AS IDENTITY), FIFO 依据
    session_id: Mapped[str] = mapped_column(String(255), nullable=False)
    user_id: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'queued'::character varying"),
    )
    payload: Mapped[Dict[str, Any]] = mapped_column(JSONB, nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    available_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utc_now)
    claim_owner: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    claim_expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    last_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utc_now, onupdate=utc_now)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
