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

"""桌面端发布记录表ORM模型(AV轮版本管理)

说明: 发布记录由管理端上传链路写入(latest/列表匿名或管理端读取),
安装包本体存OSS, files表另行登记; 本表不维护OSS对象生命周期。
"""
from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Index, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.persistence.base import Base


class DesktopReleaseModel(Base):
    """桌面端发布记录ORM模型(一次EXE版本发布)"""

    __tablename__ = "desktop_releases"
    __table_args__ = (
        # 版本号全局唯一(重复上传同版本由DB约束兜底)
        Index("uq_desktop_releases_version", "version", unique=True),
        # 最新版查询: ORDER BY created_at DESC LIMIT 1
        Index("idx_desktop_releases_created_at", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)  # 记录id(UUID)
    version: Mapped[str] = mapped_column(String(32), nullable=False)  # 版本号(x.y.z)
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")  # 发布说明
    file_id: Mapped[str] = mapped_column(String(36), nullable=False, default="")  # 安装包文件id
    file_url: Mapped[str] = mapped_column(Text, nullable=False, default="")  # 安装包OSS直链
    filename: Mapped[str] = mapped_column(String(255), nullable=False, default="")  # 原始文件名
    file_size: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)  # 大小(字节)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP"),
    )
