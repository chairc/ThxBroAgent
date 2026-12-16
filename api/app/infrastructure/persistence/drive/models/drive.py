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

"""文件库 ORM 模型。

映射文件库树、正文、共享、外链、收藏、用量与配额表；
风格对齐 knowledge 与 files 的持久化模型。
"""
import uuid
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import (
    BigInteger,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    PrimaryKeyConstraint,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from app.domain.drive.models.drive import (
    DriveContent,
    DriveEntry,
    DriveQuota,
    DriveShare,
    DriveShareLink,
    DriveUsage,
)
from app.infrastructure.persistence.base import Base


class DriveEntryModel(Base):
    """文件库树节点 ORM 模型"""
    __tablename__ = "drive_entries"
    __table_args__ = (
        PrimaryKeyConstraint("id", name="pk_drive_entries_id"),
        Index("ix_drive_entries_owner_id", "owner_id"),
        Index("ix_drive_entries_parent_id", "parent_id"),
        Index("ix_drive_entries_owner_parent", "owner_id", "parent_id"),
        Index("ix_drive_entries_file_id", "file_id"),
        # 同父目录内名称唯一；根目录 parent_id 为 NULL，需单独的部分唯一索引
        Index(
            "ux_drive_entries_owner_parent_name",
            "owner_id", "parent_id", "name",
            unique=True,
            postgresql_where=text("parent_id IS NOT NULL"),
        ),
        Index(
            "ux_drive_entries_owner_root_name",
            "owner_id", "name",
            unique=True,
            postgresql_where=text("parent_id IS NULL"),
        ),
        {"comment": "文件库树节点表"},
    )

    id: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )  # 节点id
    owner_id: Mapped[str] = mapped_column(String(255), nullable=False)  # 归属用户
    parent_id: Mapped[Optional[str]] = mapped_column(
        String(255),
        ForeignKey("drive_entries.id", ondelete="CASCADE", name="fk_drive_entries_parent"),
        nullable=True,
    )  # 父文件夹(null=根)
    entry_type: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'file'"),
    )  # 类型: folder/file
    name: Mapped[str] = mapped_column(String(512), nullable=False)  # 名称
    extension: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        server_default=text("''::character varying"),
    )  # 扩展名
    mime_type: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        server_default=text("''::character varying"),
    )  # MIME 类型
    size_bytes: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        server_default=text("0"),
    )  # 占用字节数
    file_id: Mapped[Optional[str]] = mapped_column(
        String(255),
        ForeignKey("files.id", ondelete="CASCADE", name="fk_drive_entries_file"),
        nullable=True,
    )  # 二进制对象: files.id
    content_kind: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'binary'"),
    )  # markdown/html/text/binary
    content_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        server_default=text("''::character varying"),
    )  # 文本正文哈希
    index_status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'ready'"),
    )  # 检索索引状态
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP(0)"),
    )  # 创建时间
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP(0)"),
        onupdate=datetime.now,
    )  # 更新时间

    @classmethod
    def from_domain(cls, entry: DriveEntry) -> "DriveEntryModel":
        """从领域模型构建 ORM 模型

        Args:
            entry: 文件库树节点
        """
        return cls(
            **entry.model_dump(
                mode="python",
                exclude={"created_at", "updated_at"},
            )
        )

    def to_domain(self) -> DriveEntry:
        """将 ORM 模型转换为领域模型"""
        return DriveEntry.model_validate(self, from_attributes=True)

    def update_from_domain(self, entry: DriveEntry) -> None:
        """从领域模型更新 ORM 数据

        Args:
            entry: 文件库树节点
        """
        data = entry.model_dump(
            mode="python",
            exclude={"id", "owner_id", "created_at", "updated_at"},
        )
        for field, value in data.items():
            setattr(self, field, value)


class DriveContentModel(Base):
    """文件库文本正文 ORM 模型"""
    __tablename__ = "drive_contents"
    __table_args__ = (
        PrimaryKeyConstraint("entry_id", name="pk_drive_contents_entry_id"),
        Index("ix_drive_contents_search_vector", "search_vector", postgresql_using="gin"),
        {"comment": "文件库文本正文表"},
    )

    entry_id: Mapped[str] = mapped_column(
        String(255),
        ForeignKey("drive_entries.id", ondelete="CASCADE", name="fk_drive_contents_entry"),
        nullable=False,
        primary_key=True,
    )  # 所属节点
    text_content: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        server_default=text("''::text"),
    )  # 正文/抽取文本
    char_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("0"),
    )  # 正文字符数
    # FTS 向量由仓储以 func.to_tsvector('simple', tokens) 参数化写入
    search_vector: Mapped[Optional[Any]] = mapped_column(TSVECTOR, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP(0)"),
        onupdate=datetime.now,
    )  # 更新时间

    @classmethod
    def from_domain(cls, content: DriveContent) -> "DriveContentModel":
        """从领域模型构建 ORM 模型

        Args:
            content: 文本正文
        """
        return cls(
            **content.model_dump(
                mode="python",
                exclude={"updated_at"},
            )
        )

    def to_domain(self) -> DriveContent:
        """将 ORM 模型转换为领域模型"""
        return DriveContent.model_validate(self, from_attributes=True)


class DriveShareModel(Base):
    """站内共享 ORM 模型"""
    __tablename__ = "drive_shares"
    __table_args__ = (
        PrimaryKeyConstraint("id", name="pk_drive_shares_id"),
        UniqueConstraint(
            "entry_id", "grantee_user_id",
            name="uq_drive_shares_entry_grantee",
        ),
        Index("ix_drive_shares_grantee_user_id", "grantee_user_id"),
        {"comment": "文件库站内共享表"},
    )

    id: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )  # 共享id
    entry_id: Mapped[str] = mapped_column(
        String(255),
        ForeignKey("drive_entries.id", ondelete="CASCADE", name="fk_drive_shares_entry"),
        nullable=False,
    )  # 被共享节点
    grantee_user_id: Mapped[str] = mapped_column(String(255), nullable=False)  # 被授权用户
    permission: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'viewer'"),
    )  # viewer/editor
    created_by: Mapped[str] = mapped_column(String(255), nullable=False)  # 授权人
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP(0)"),
    )  # 创建时间

    @classmethod
    def from_domain(cls, share: DriveShare) -> "DriveShareModel":
        """从领域模型构建 ORM 模型

        Args:
            share: 共享记录
        """
        return cls(
            **share.model_dump(
                mode="python",
                exclude={"created_at"},
            )
        )

    def to_domain(self) -> DriveShare:
        """将 ORM 模型转换为领域模型"""
        return DriveShare.model_validate(self, from_attributes=True)


class DriveShareLinkModel(Base):
    """外链分享 ORM 模型"""
    __tablename__ = "drive_share_links"
    __table_args__ = (
        PrimaryKeyConstraint("id", name="pk_drive_share_links_id"),
        UniqueConstraint("token", name="uq_drive_share_links_token"),
        Index("ix_drive_share_links_entry_id", "entry_id"),
        {"comment": "文件库外链分享表"},
    )

    id: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )  # 外链id
    entry_id: Mapped[str] = mapped_column(
        String(255),
        ForeignKey("drive_entries.id", ondelete="CASCADE", name="fk_drive_share_links_entry"),
        nullable=False,
    )  # 被分享节点
    token: Mapped[str] = mapped_column(String(128), nullable=False)  # 外链令牌
    permission: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'viewer'"),
    )  # 固定只读
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)  # 过期时间
    password_hash: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        server_default=text("''::character varying"),
    )  # 访问密码哈希
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)  # 撤销时间
    created_by: Mapped[str] = mapped_column(String(255), nullable=False)  # 创建人
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP(0)"),
    )  # 创建时间

    @classmethod
    def from_domain(cls, link: DriveShareLink) -> "DriveShareLinkModel":
        """从领域模型构建 ORM 模型

        Args:
            link: 外链记录
        """
        return cls(
            **link.model_dump(
                mode="python",
                exclude={"created_at"},
            )
        )

    def to_domain(self) -> DriveShareLink:
        """将 ORM 模型转换为领域模型"""
        return DriveShareLink.model_validate(self, from_attributes=True)


class DriveFavoriteModel(Base):
    """收藏 ORM 模型"""
    __tablename__ = "drive_favorites"
    __table_args__ = (
        PrimaryKeyConstraint("user_id", "entry_id", name="pk_drive_favorites"),
        Index("ix_drive_favorites_entry_id", "entry_id"),
        {"comment": "文件库收藏表"},
    )

    user_id: Mapped[str] = mapped_column(String(255), nullable=False)  # 收藏人
    entry_id: Mapped[str] = mapped_column(
        String(255),
        ForeignKey("drive_entries.id", ondelete="CASCADE", name="fk_drive_favorites_entry"),
        nullable=False,
    )  # 被收藏节点
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP(0)"),
    )  # 收藏时间


class DriveUsageModel(Base):
    """用户用量 ORM 模型"""
    __tablename__ = "drive_usage"
    __table_args__ = (
        PrimaryKeyConstraint("user_id", name="pk_drive_usage_user_id"),
        {"comment": "文件库用户用量表"},
    )

    user_id: Mapped[str] = mapped_column(String(255), nullable=False)  # 用户id
    used_bytes: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        server_default=text("0"),
    )  # 已用字节数
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP(0)"),
        onupdate=datetime.now,
    )  # 更新时间

    def to_domain(self) -> DriveUsage:
        """将 ORM 模型转换为领域模型"""
        return DriveUsage.model_validate(self, from_attributes=True)


class DriveQuotaModel(Base):
    """单用户配额 ORM 模型"""
    __tablename__ = "drive_user_quotas"
    __table_args__ = (
        PrimaryKeyConstraint("user_id", name="pk_drive_user_quotas_user_id"),
        {"comment": "文件库单用户配额表"},
    )

    user_id: Mapped[str] = mapped_column(String(255), nullable=False)  # 用户id
    quota_bytes: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        server_default=text("0"),
    )  # 配额字节(0=不限)
    updated_by: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        server_default=text("''::character varying"),
    )  # 最后修改人
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP(0)"),
        onupdate=datetime.now,
    )  # 更新时间

    def to_domain(self) -> DriveQuota:
        """将 ORM 模型转换为领域模型"""
        return DriveQuota.model_validate(self, from_attributes=True)
