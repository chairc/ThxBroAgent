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

"""Q3工具治理: 工具调用审计ORM模型

风格对齐 infrastructure/models/automation.py: naive DateTime +
CURRENT_TIMESTAMP(0) server_default;查询路径(会话+工具+指纹)建复合索引。
"""
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Index, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.persistence.base import Base
from app.domain.agents.models.tool_audit import ToolAuditLog


class ToolAuditLogModel(Base):
    """工具调用审计ORM模型"""
    __tablename__ = "tool_audit_logs"
    __table_args__ = (
        Index("ix_tool_audit_session_tool_digest", "session_id", "tool_name", "args_digest"),
        Index("ix_tool_audit_session", "session_id"),
    )

    id: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    session_id: Mapped[str] = mapped_column(String(64), nullable=False)
    user_id: Mapped[str] = mapped_column(String(255), nullable=False)
    tool_name: Mapped[str] = mapped_column(String(128), nullable=False)
    effect: Mapped[str] = mapped_column(String(16), nullable=False)
    decision: Mapped[str] = mapped_column(String(32), nullable=False)
    args_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    args_summary: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        server_default=text("''::text"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP(0)"),
    )

    @classmethod
    def from_domain(cls, log: ToolAuditLog) -> "ToolAuditLogModel":
        """从审计领域模型构建ORM模型

        Args:
            log: 日志记录器
        """
        return cls(**log.model_dump(mode="python"))

    def to_domain(self) -> ToolAuditLog:
        """将ORM模型转换为领域模型"""
        return ToolAuditLog.model_validate(self, from_attributes=True)