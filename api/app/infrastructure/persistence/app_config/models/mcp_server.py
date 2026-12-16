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

"""MCP服务配置ORM模型(配置落库)"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import String, Boolean, Text, DateTime, Integer, ForeignKey, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.persistence.base import Base


class MCPServerModel(Base):
    """MCP服务配置ORM模型

    从config.yaml迁移至数据库,支持管理员通过UI动态管理MCP服务配置。
    category字段区分系统MCP(system,公共)与平台MCP(platform,需授权)。
    """
    __tablename__ = "mcp_servers"
    __table_args__ = ({"comment": "MCP服务配置表"},)

    name: Mapped[str] = mapped_column(
        String(255), nullable=False, primary_key=True,
    )
    transport: Mapped[str] = mapped_column(
        String(50), nullable=False, server_default=text("'streamable_http'"),
    )
    enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true"),
    )
    description: Mapped[Optional[str]] = mapped_column(
        Text, nullable=True,
    )
    env: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSONB, nullable=True,
    )
    requires_auth: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false"),
    )
    # 鉴权策略(none/static_headers/sso_user/service_account);requires_auth为遗留开关
    auth_scheme: Mapped[str] = mapped_column(
        String(30), nullable=False, server_default=text("'none'"),
    )
    # sso_user策略的自定义令牌注入头名(None=兼容模式双写Authorization)
    auth_token_header: Mapped[Optional[str]] = mapped_column(
        String(128), nullable=True,
    )
    # service_account策略的OAuth2凭证(client_id/client_secret/scope/token_endpoint)
    service_auth: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSONB, nullable=True,
    )
    command: Mapped[Optional[str]] = mapped_column(
        String(255), nullable=True,
    )
    args: Mapped[Optional[List[str]]] = mapped_column(
        JSONB, nullable=True,
    )
    url: Mapped[Optional[str]] = mapped_column(
        String(512), nullable=True,
    )
    headers: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSONB, nullable=True,
    )
    # 所有者(None=系统/平台全局配置;非空=用户自建配置,仅本人可见可用)
    owner_user_id: Mapped[Optional[str]] = mapped_column(
        String(255), ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True, index=True,
    )
    # 权限分类: system(系统公共) / platform(平台权限,需授权) / user(用户自建,仅本人)
    category: Mapped[str] = mapped_column(
        String(50), nullable=False, server_default=text("'system'"),
    )
    platform_name: Mapped[Optional[str]] = mapped_column(
        String(255), nullable=True,
    )
    # 可缓存工具白名单(bare tool name),运行时聚合为 mcp_{server}_{tool} 完整名
    cacheable_tools: Mapped[Optional[List[str]]] = mapped_column(
        JSONB, nullable=True, server_default=text("'[]'::jsonb"),
    )
    # 幂等去重工具白名单(bare tool name),运行时聚合为 mcp_{server}_{tool} 完整名
    idempotent_tools: Mapped[Optional[List[str]]] = mapped_column(
        JSONB, nullable=True, server_default=text("'[]'::jsonb"),
    )
    # 单次工具调用超时(秒;None=使用平台默认值,P2连接池消费)
    invoke_timeout: Mapped[Optional[int]] = mapped_column(
        Integer, nullable=True,
    )
    # 单服务并发上限(背压信号量;None=使用平台默认值,P2连接池消费)
    max_concurrency: Mapped[Optional[int]] = mapped_column(
        Integer, nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP(0)"),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP(0)"),
        onupdate=datetime.now,
    )
