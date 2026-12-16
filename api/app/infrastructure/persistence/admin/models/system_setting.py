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

"""系统设置ORM模型

设计要点:
- key 唯一, value 使用 JSONB 承载字符串/布尔/对象(品牌名、导航显隐、配置点分路径值)
- 表中仅存"覆盖项", 未写入的键继续沿用 config.yaml / core/config.py 默认值
"""
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, Index, PrimaryKeyConstraint, String, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.persistence.base import Base


class SystemSettingModel(Base):
    """系统设置ORM模型"""
    __tablename__ = "system_settings"
    __table_args__ = (
        PrimaryKeyConstraint("id", name="pk_system_settings_id"),
        Index("uq_system_settings_key", "key", unique=True),
        {"comment": "系统设置表(DB配置 > config.yaml > 代码默认值)"},
    )

    id: Mapped[str] = mapped_column(
        String(36),
        nullable=False,
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )  # 设置项id
    key: Mapped[str] = mapped_column(String(200), nullable=False)  # 设置键
    value: Mapped[Any] = mapped_column(JSONB, nullable=False)  # 设置值(JSON)
    updated_by: Mapped[str] = mapped_column(String(36), nullable=True)  # 最近修改人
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
