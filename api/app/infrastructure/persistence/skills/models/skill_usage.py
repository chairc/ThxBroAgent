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

"""技能使用记录表ORM模型(C4效果回流)

说明: 仅追加写入(每次skill工具调用一行)+终局批量回填session_done,
无更新/删除场景; 统计走GROUP BY聚合, 不建额外汇总表。
"""
from datetime import datetime

from sqlalchemy import String, DateTime, Index, Boolean, text
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.persistence.base import Base


class SkillUsageModel(Base):
    """技能使用记录ORM模型(每次skill工具调用一行)"""

    __tablename__ = "skill_usages"
    __table_args__ = (
        # 会话终局回填: UPDATE ... WHERE session_id=?
        Index("idx_skill_usages_session", "session_id"),
        # 技能维度统计: GROUP BY skill_name ORDER BY count(*) DESC
        Index("idx_skill_usages_skill", "skill_name", "created_at"),
        # 统一技能ID统计: 关联稳定技能ID与版本ID(迁移后新记录)
        Index("idx_skill_usages_skill_id", "skill_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)  # 记录id(UUID)
    skill_name: Mapped[str] = mapped_column(String(64), nullable=False)  # 技能名(兼容旧记录)
    skill_id: Mapped[str] = mapped_column(String(36), nullable=False, default="")  # 稳定技能ID
    version_id: Mapped[str] = mapped_column(String(36), nullable=False, default="")  # 版本ID
    session_id: Mapped[str] = mapped_column(String(255), nullable=False)  # 归属会话
    user_id: Mapped[str] = mapped_column(String(64), nullable=False, default="")  # 归属用户
    matched_query: Mapped[str] = mapped_column(String(255), nullable=False, default="")  # 触发查询快照
    tool_success: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)  # 工具调用成功
    session_done: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)  # 会话终局done
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP"),
    )
