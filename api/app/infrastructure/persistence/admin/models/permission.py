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

"""用户MCP/A2A平台权限映射ORM模型"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import String, DateTime, ForeignKey, text
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.persistence.base import Base


class UserMcpPermissionModel(Base):
    """用户-MCP平台权限映射

    仅记录平台MCP(category=platform)的授权关系。
    系统MCP(category=system)所有用户均可使用,无需记录权限。
    """
    __tablename__ = "user_mcp_permissions"
    __table_args__ = ({"comment": "用户MCP平台权限映射表"},)

    user_id: Mapped[str] = mapped_column(
        String(255), ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False, primary_key=True,
    )
    mcp_server_name: Mapped[str] = mapped_column(
        String(255), ForeignKey("mcp_servers.name", ondelete="CASCADE"),
        nullable=False, primary_key=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP(0)"),
    )


class UserMcpApiKeyModel(Base):
    """用户-MCP服务个人API Key(B模式)

    业务系统为用户分发的MCP密钥,由本平台管理员在为用户分配MCP时统一配置;
    user_api_key策略的MCP调用按(用户,服务)注入对应密钥。
    存储: 由 credential_cipher 加密(enc:v1: 前缀), 读取时解密; 历史明文读兼容。
    API 侧 write-only 不回显明文。
    """
    __tablename__ = "user_mcp_api_keys"
    __table_args__ = ({"comment": "用户MCP个人API Key表(B模式)"},)

    user_id: Mapped[str] = mapped_column(
        String(255), ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False, primary_key=True,
    )
    mcp_server_name: Mapped[str] = mapped_column(
        String(255), ForeignKey("mcp_servers.name", ondelete="CASCADE"),
        nullable=False, primary_key=True,
    )
    api_key: Mapped[str] = mapped_column(
        # 加密后长度膨胀(前缀+base64), 512 可能不足, 扩到 2048
        String(2048), nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP(0)"),
        onupdate=datetime.now,
    )


class UserA2aPermissionModel(Base):
    """用户-A2A平台权限映射

    仅记录平台A2A(category=platform)的授权关系。
    """
    __tablename__ = "user_a2a_permissions"
    __table_args__ = ({"comment": "用户A2A平台权限映射表"},)

    user_id: Mapped[str] = mapped_column(
        String(255), ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False, primary_key=True,
    )
    a2a_server_id: Mapped[str] = mapped_column(
        String(255), ForeignKey("a2a_servers.id", ondelete="CASCADE"),
        nullable=False, primary_key=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP(0)"),
    )
