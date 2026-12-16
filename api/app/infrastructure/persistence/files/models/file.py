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

"""文件 ORM 模型。

映射文件元数据表，并提供与领域模型的转换。
"""
import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    String,
    Integer,
    DateTime,
    text,
    PrimaryKeyConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.persistence.base import Base
from app.domain.files.models.file import File


class FileModel(Base):
    """文件数据ORM模型"""
    __tablename__ = "files"
    __table_args__ = (
        PrimaryKeyConstraint("id", name="pk_files_id"),
    )

    id: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )  # 文件id
    filename: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        server_default=text("''::character varying"),
    )  # 文件名字
    filepath: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        server_default=text("''::character varying"),
    )  # 文件路径
    key: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        server_default=text("''::character varying"),
    )  # 腾讯云cos对象存储中的文件路径
    extension: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        server_default=text("''::character varying"),
    )  # 文件扩展名
    mime_type: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        server_default=text("''::character varying"),
    )  # 文件mime-type类型
    size: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("0"),
    )  # 文件大小
    sync_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        server_default=text("'SYNCED'"),
    )  # 同步状态 SYNCED | SYNCING | PENDING | FAILED | LOST
    source: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        server_default=text("'scan'"),
    )  # 来源语义(P5): attachment(附件声明) | scan(扫描发现) | skill(技能文件)
    is_final: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("true"),
    )  # 交付物语义(P5): True=最终交付物; False=过程文件(前端折叠展示)
    retry_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("0"),
    )  # OSS同步重试轮次(P3退避)
    last_error: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        server_default=text("''"),
    )  # 最近一次同步失败原因(排查+前端提示)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        onupdate=datetime.now,
        server_default=text("CURRENT_TIMESTAMP(0)"),
    )  # 更新时间
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP(0)"),
    )  # 创建时间

    @classmethod
    def from_domain(cls, file: File) -> "FileModel":
        """从领域模型创建ORM模型(仅映射ORM已定义列,领域新字段未加列时自动忽略)

        Args:
            file: 文件对象
        """
        columns = cls.__table__.columns.keys()
        payload = {k: v for k, v in file.model_dump(mode="json").items() if k in columns}
        return cls(**payload)

    def to_domain(self) -> File:
        """将ORM模型转换为领域模型"""
        return File.model_validate(self, from_attributes=True)

    def update_from_domain(self, file: File) -> None:
        """从领域模型更新数据(仅更新ORM已定义列,防止未映射属性静默脏写)

        Args:
            file: 文件对象
        """
        columns = self.__table__.columns.keys()
        for field, value in file.model_dump(mode="json").items():
            if field in columns:
                setattr(self, field, value)