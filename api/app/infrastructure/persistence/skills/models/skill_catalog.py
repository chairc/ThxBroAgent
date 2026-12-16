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

"""技能中心ORM模型: skills / skill_versions / skill_assets / skill_user_states

设计要点:
- skills.id 为稳定技能ID, 名称不作主键
- skill_versions 追加写不可变, 回滚也新增版本
- skill_assets 按版本保存资源, content 存文本或base64(内容体量小, 先用DB存储;
  仓储接口隔离, 后续可切对象存储)
- skill_user_states 记录安装/启用/收藏, (user_id, skill_id) 唯一
"""
from datetime import datetime
from typing import Any, Dict

from sqlalchemy import (
    Boolean,
    DateTime,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.persistence.base import Base


class SkillModel(Base):
    """技能主表"""
    __tablename__ = "skills"
    __table_args__ = (
        UniqueConstraint("owner_user_id", "name", name="uq_skills_owner_name"),
        Index("idx_skills_scope_status", "scope", "status", "enabled"),
        Index("idx_skills_owner", "owner_user_id", "updated_at"),
        Index("idx_skills_source", "source_type", "updated_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str] = mapped_column(String(1000), nullable=False, default="")
    category: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    tags: Mapped[Any] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    keywords: Mapped[Any] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    file_extensions: Mapped[Any] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    scope: Mapped[str] = mapped_column(String(20), nullable=False, default="personal")
    source_type: Mapped[str] = mapped_column(String(24), nullable=False, default="user_created")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="published")
    visibility: Mapped[str] = mapped_column(String(16), nullable=False, default="private")
    owner_user_id: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    current_version_id: Mapped[str] = mapped_column(String(36), nullable=True)
    current_version_no: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    metadata_json: Mapped[Dict[str, Any]] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    requires_json: Mapped[Dict[str, Any]] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    dependency_json: Mapped[Dict[str, Any]] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    source_session_id: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    source_message_id: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    # 审核状态(D3): draft/pending/approved/rejected, 控制 public 技能对他人可见性
    review_status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="approved", server_default=text("'approved'"),
    )
    review_reason: Mapped[str] = mapped_column(
        Text, nullable=False, default="", server_default=text("''"),
    )
    reviewed_by: Mapped[str] = mapped_column(String(64), nullable=True)
    reviewed_at: Mapped[datetime] = mapped_column(DateTime, nullable=True)
    submitted_at: Mapped[datetime] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP"),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP"),
    )


class SkillVersionModel(Base):
    """技能版本表(不可变)"""
    __tablename__ = "skill_versions"
    __table_args__ = (
        UniqueConstraint("skill_id", "version_no", name="uq_skill_versions_no"),
        Index("idx_skill_versions_skill", "skill_id", "version_no"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    skill_id: Mapped[str] = mapped_column(String(36), nullable=False)
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)       # 完整SKILL.md
    body: Mapped[str] = mapped_column(Text, nullable=False, default="")  # 正文
    metadata_json: Mapped[Dict[str, Any]] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    author_user_id: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    change_note: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    review_status: Mapped[str] = mapped_column(String(16), nullable=False, default="approved")
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP"),
    )


class SkillAssetModel(Base):
    """技能资源表(按版本)"""
    __tablename__ = "skill_assets"
    __table_args__ = (
        UniqueConstraint("version_id", "relative_path", name="uq_skill_assets_version_path"),
        Index("idx_skill_assets_skill", "skill_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    skill_id: Mapped[str] = mapped_column(String(36), nullable=False)
    version_id: Mapped[str] = mapped_column(String(36), nullable=False)
    relative_path: Mapped[str] = mapped_column(String(512), nullable=False)
    media_type: Mapped[str] = mapped_column(String(128), nullable=False, default="text/plain")
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    content: Mapped[str] = mapped_column(Text, nullable=False, default="")
    content_encoding: Mapped[str] = mapped_column(String(16), nullable=False, default="text")
    storage_url: Mapped[str] = mapped_column(String(1024), nullable=False, default="")
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP"),
    )


class SkillUserStateModel(Base):
    """技能用户关系表(安装/启用/收藏)"""
    __tablename__ = "skill_user_states"
    __table_args__ = (
        UniqueConstraint("user_id", "skill_id", name="uq_skill_user_states_user_skill"),
        Index("idx_skill_user_states_user", "user_id", "installed", "favorite"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64), nullable=False)
    skill_id: Mapped[str] = mapped_column(String(36), nullable=False)
    installed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    favorite: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    installed_at: Mapped[datetime] = mapped_column(DateTime, nullable=True)
    favorited_at: Mapped[datetime] = mapped_column(DateTime, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP"),
    )
