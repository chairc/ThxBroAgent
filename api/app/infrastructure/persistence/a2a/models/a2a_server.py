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

"""A2A服务配置ORM模型(配置落库)"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import String, Boolean, DateTime, ForeignKey, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.persistence.base import Base


class A2AServerModel(Base):
    """A2A服务配置ORM模型

    从config.yaml迁移至数据库,支持管理员通过UI动态管理A2A服务配置。
    """
    __tablename__ = "a2a_servers"
    __table_args__ = ({"comment": "A2A服务配置表"},)

    id: Mapped[str] = mapped_column(
        String(255), nullable=False, primary_key=True,
    )
    base_url: Mapped[str] = mapped_column(
        String(512), nullable=False,
    )
    enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true"),
    )
    # 所有者(None=系统/平台全局配置;非空=用户自建配置,仅本人可见可用)
    owner_user_id: Mapped[Optional[str]] = mapped_column(
        String(255), ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True, index=True,
    )
    category: Mapped[str] = mapped_column(
        String(50), nullable=False, server_default=text("'system'"),
    )
    platform_name: Mapped[Optional[str]] = mapped_column(
        String(255), nullable=True,
    )
    # 出站鉴权策略与凭证(none=禁止委派;凭证JSONB,管理端不回显明文)
    auth_scheme: Mapped[str] = mapped_column(
        String(30), nullable=False, server_default=text("'none'"),
    )
    auth_token_header: Mapped[Optional[str]] = mapped_column(
        String(128), nullable=True,
    )
    auth_config: Mapped[Optional[dict]] = mapped_column(
        JSONB, nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP(0)"),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP(0)"),
        onupdate=datetime.now,
    )
