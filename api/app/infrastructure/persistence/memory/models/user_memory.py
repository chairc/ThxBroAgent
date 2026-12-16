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

"""用户长期记忆表ORM模型(L2, 双形态升级方案轨道三M1)

检索链路与knowledge_chunks/session_events同款: 应用层CJK bigram预分词 →
to_tsvector('simple', tokens) → GIN倒排, 支撑memory_search工具与
会话启动冻结快照注入。
"""
from datetime import datetime
from typing import Any

from sqlalchemy import String, DateTime, Index, text
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.persistence.base import Base


class UserMemoryModel(Base):
    """用户长期记忆ORM模型(每条记忆一行)"""

    __tablename__ = "user_memories"
    __table_args__ = (
        # 属主查询: 我的记忆页/冻结快照 WHERE user_id=? AND status='active'
        Index("idx_user_memories_user", "user_id", "status", "updated_at"),
        # Q3分域查询: 按(bot_id, user_id)分片检索/查重/快照
        Index(
            "idx_user_memories_scope",
            "user_id", "memory_scope", "bot_id", "status", "updated_at",
        ),
        # P1-1项目域查询: 按(project_id, user_id)分片检索/查重/快照
        Index(
            "idx_user_memories_project",
            "user_id", "project_id", "status", "updated_at",
        ),
        # P1-1分域唯一: 同域同文不重复沉淀; 不同项目/不同Bot允许同文
        Index(
            "uq_user_memories_active_domain",
            "user_id", "memory_scope", "bot_id", "project_id", "content",
            unique=True,
            postgresql_where=text("status = 'active'"),
        ),
        # L2全文检索: 记忆正文CJK预分词FTS向量(GIN倒排)
        Index("idx_user_memories_fts", "search_vector", postgresql_using="gin"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)  # 记忆id(UUID)
    user_id: Mapped[str] = mapped_column(String(64), nullable=False, index=False)  # 归属用户
    content: Mapped[str] = mapped_column(String(500), nullable=False)  # 记忆正文(规范化短句)
    category: Mapped[str] = mapped_column(String(16), nullable=False)  # preference/fact/project
    source_session_id: Mapped[str] = mapped_column(String(255), nullable=False, default="")  # 来源会话
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active")  # active/archived
    # Q3分域: shared=用户域共享(默认,兼容存量), isolated=Bot角色域(按bot_id分片)
    memory_scope: Mapped[str] = mapped_column(
        String(16), nullable=False, default="shared", server_default=text("'shared'"),
    )
    bot_id: Mapped[str] = mapped_column(
        String(64), nullable=False, default="", server_default=text("''"),
    )
    # P1-1项目域: project=按项目分片, 其他域恒为空串(存量行回填空串)
    project_id: Mapped[str] = mapped_column(
        String(64), nullable=False, default="", server_default=text("''"),
    )
    # 检索索引: 写入时应用层CJK预分词+to_tsvector('simple'), 与knowledge_chunks同款链路
    search_vector: Mapped[Any] = mapped_column(TSVECTOR, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP"),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP"),
    )
