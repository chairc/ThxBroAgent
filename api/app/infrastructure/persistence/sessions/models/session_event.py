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

"""会话事件表ORM模型(T2.1, 1000人并发方案)

背景: sessions.events jsonb 单行存全会话事件,任务轮询期间整行读取+反序列化,
200并发活跃任务时DB读带宽与api CPU双重放大。

设计: 事件拆为独立行表,轮询走游标增量读(WHERE session_id=? AND id > :cursor),
仅传输新增行。sessions.events jsonb 列保留并由 add_event 双写维护(迁移观察期
单一权威读源仍为jsonb,新表服务增量轮询;观察期后jsonb列下线)。
"""
from datetime import datetime
from typing import Dict, Any

from sqlalchemy import (
    BigInteger,
    String,
    DateTime,
    text,
    Index,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.persistence.base import Base


class SessionEventModel(Base):
    """会话事件ORM模型(每事件一行,游标增量读)"""

    __tablename__ = "session_events"
    __table_args__ = (
        # 游标增量读索引: WHERE session_id=? AND id > ? ORDER BY id
        Index("idx_session_events_sid_id", "session_id", "id"),
        # 双写/回填幂等约束: 同会话同事件id只落一行
        UniqueConstraint("session_id", "event_id", name="uq_session_events_sid_eid"),
        # L3跨会话全文召回: 消息类事件的CJK bigram预分词FTS向量(GIN倒排)
        Index("idx_session_events_fts", "search_vector", postgresql_using="gin"),
    )

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True,
    )  # 全局自增游标(轮询位点,与事件自身id解耦)
    session_id: Mapped[str] = mapped_column(String(255), nullable=False)  # 所属会话id
    event_id: Mapped[str] = mapped_column(String(255), nullable=False)  # 事件自身id(如"1787382325555-0",供前端Last-Event-ID定位)
    event: Mapped[Dict[str, Any]] = mapped_column(JSONB, nullable=False)  # 事件完整载荷
    # L3召回索引: 仅user/assistant消息事件写入(工具/心跳等噪音不索引);
    # 写入时应用层CJK预分词+to_tsvector('simple'),与knowledge_chunks同款链路
    search_vector: Mapped[Any] = mapped_column(TSVECTOR, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )  # 落库时间
