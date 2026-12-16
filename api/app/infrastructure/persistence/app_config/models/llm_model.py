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

"""模型目录 ORM 模型（模型清单 / 按天用量 / 逐轮审计）。

模型配置从 config.yaml 迁移到数据库：官方模型（平台付费、免费开放）与个人模型
（用户自带密钥）同表，用 `scope` + `owner_user_id` 区分；密钥以
`CredentialCipher` 密文落库，仅在仓储边界解密。
"""
from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import TYPE_CHECKING, Any, Dict, Optional

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.persistence.base import Base

if TYPE_CHECKING:
    from app.domain.app_config.models.llm_model import LLMModel


class LLMModelModel(Base):
    """模型清单表（官方与个人模型同表）

    唯一性由 PostgreSQL 部分唯一索引保证：官方按名称唯一、个人按
    (owner_user_id, 名称) 唯一、每个 scope/owner 至多一条默认模型。
    """
    __tablename__ = "llm_models"
    __table_args__ = (
        Index(
            "uq_llm_models_official_name", "display_name", unique=True,
            postgresql_where=text("scope = 'official'"),
        ),
        Index(
            "uq_llm_models_personal_name", "owner_user_id", "display_name", unique=True,
            postgresql_where=text("scope = 'personal'"),
        ),
        Index(
            "uq_llm_models_official_default", "is_default", unique=True,
            postgresql_where=text("scope = 'official' AND is_default"),
        ),
        Index(
            "uq_llm_models_personal_default", "owner_user_id", unique=True,
            postgresql_where=text("scope = 'personal' AND is_default"),
        ),
        {"comment": "模型目录表(官方与个人模型同表)"},
    )

    id: Mapped[str] = mapped_column(
        String(36), nullable=False, primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    scope: Mapped[str] = mapped_column(
        String(16), nullable=False, index=True,
    )
    # 官方模型恒为 NULL；个人模型必填，用户删除时级联清理
    owner_user_id: Mapped[Optional[str]] = mapped_column(
        String(255), ForeignKey("users.id", ondelete="CASCADE"),
        nullable=True, index=True,
    )
    display_name: Mapped[str] = mapped_column(String(128), nullable=False)
    provider: Mapped[str] = mapped_column(
        String(32), nullable=False, server_default=text("'openai'"),
    )
    base_url: Mapped[str] = mapped_column(String(512), nullable=False)
    model_name: Mapped[str] = mapped_column(String(255), nullable=False)
    api_key_cipher: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # 末4位提示串，仅供界面展示
    api_key_hint: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    context_window: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("64000"),
    )
    max_output_tokens: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("8192"),
    )
    # auto/true/false 三态，auto 由 infer_image_support 按模型名推断
    supports_vision: Mapped[str] = mapped_column(
        String(8), nullable=False, server_default=text("'auto'"),
    )
    supports_tools: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true"),
    )
    supports_thinking: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true"),
    )
    is_default: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false"),
    )
    enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true"),
    )
    # 每日配额（0=不限），仅官方模型生效
    daily_request_limit: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0"),
    )
    daily_token_limit: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0"),
    )
    health_status: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'unknown'"),
    )
    health_checked_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime, nullable=True,
    )
    health_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # 生成参数与厂商差异参数：temperature/reasoning_effort/max_retries 等
    params: Mapped[Dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP(0)"),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP(0)"),
        onupdate=datetime.now,
    )

    def to_domain(self, api_key: Optional[str]) -> "LLMModel":
        """转换为领域模型

        Args:
            api_key: 已解密的密钥明文（解密失败时为空串）
        """
        from app.domain.app_config.models.llm_model import (
            LLMModel,
            ModelHealthStatus,
            ModelProvider,
            ModelScope,
        )

        return LLMModel(
            id=self.id,
            scope=ModelScope(self.scope),
            owner_user_id=self.owner_user_id,
            display_name=self.display_name,
            provider=ModelProvider(self.provider),
            base_url=self.base_url,
            model_name=self.model_name,
            api_key=api_key or "",
            api_key_hint=self.api_key_hint,
            context_window=self.context_window,
            max_output_tokens=self.max_output_tokens,
            supports_vision=self.supports_vision,
            supports_tools=self.supports_tools,
            supports_thinking=self.supports_thinking,
            is_default=self.is_default,
            enabled=self.enabled,
            daily_request_limit=self.daily_request_limit,
            daily_token_limit=self.daily_token_limit,
            health_status=ModelHealthStatus(self.health_status),
            health_checked_at=self.health_checked_at,
            health_error=self.health_error,
            params=dict(self.params or {}),
            created_at=self.created_at,
            updated_at=self.updated_at,
        )

    @classmethod
    def from_domain(
            cls, model: "LLMModel", api_key_cipher: Optional[str],
    ) -> "LLMModelModel":
        """由领域模型构造 ORM 行

        Args:
            model: 领域模型
            api_key_cipher: 已加密的密钥密文（无密钥时为 None）
        """
        from app.domain.app_config.models.llm_model import to_vision_state_value

        return cls(
            id=model.id,
            scope=model.scope.value,
            owner_user_id=model.owner_user_id,
            display_name=model.display_name,
            provider=model.provider.value,
            base_url=model.base_url,
            model_name=model.model_name,
            api_key_cipher=api_key_cipher,
            api_key_hint=model.api_key_hint,
            context_window=model.context_window,
            max_output_tokens=model.max_output_tokens,
            supports_vision=to_vision_state_value(model.supports_vision),
            supports_tools=model.supports_tools,
            supports_thinking=model.supports_thinking,
            is_default=model.is_default,
            enabled=model.enabled,
            daily_request_limit=model.daily_request_limit,
            daily_token_limit=model.daily_token_limit,
            health_status=model.health_status.value,
            health_checked_at=model.health_checked_at,
            health_error=model.health_error,
            params=dict(model.params or {}),
            created_at=model.created_at or datetime.now(),
            updated_at=model.updated_at or datetime.now(),
        )


class LLMUsageDailyModel(Base):
    """模型用量按天聚合表（配额预检与报表共用）

    写入使用 `INSERT ... ON CONFLICT DO UPDATE` 原子累加。
    """
    __tablename__ = "llm_usage_daily"
    __table_args__ = (
        Index("ix_llm_usage_daily_usage_date", "usage_date"),
        Index("ix_llm_usage_daily_model_date", "model_id", "usage_date"),
        {"comment": "模型用量按天聚合表"},
    )

    user_id: Mapped[str] = mapped_column(
        String(255), ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False, primary_key=True,
    )
    model_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("llm_models.id", ondelete="CASCADE"),
        nullable=False, primary_key=True,
    )
    usage_date: Mapped[date] = mapped_column(Date, nullable=False, primary_key=True)
    request_count: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0"),
    )
    prompt_tokens: Mapped[int] = mapped_column(
        BigInteger, nullable=False, server_default=text("0"),
    )
    completion_tokens: Mapped[int] = mapped_column(
        BigInteger, nullable=False, server_default=text("0"),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP(0)"),
        onupdate=datetime.now,
    )


class LLMCallAuditModel(Base):
    """逐轮调用审计表（保留 30 天）

    `model_id` 在模型删除后置空，`model_name` 为快照，保证审计仍可读。
    """
    __tablename__ = "llm_call_audit"
    __table_args__ = (
        Index("ix_llm_call_audit_created_at", "created_at"),
        Index("ix_llm_call_audit_session_id", "session_id"),
        {"comment": "模型调用逐轮审计表"},
    )

    id: Mapped[int] = mapped_column(
        BigInteger, primary_key=True, autoincrement=True,
    )
    user_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    model_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("llm_models.id", ondelete="SET NULL"), nullable=True,
    )
    model_name: Mapped[str] = mapped_column(String(255), nullable=False)
    scope: Mapped[str] = mapped_column(String(16), nullable=False)
    session_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    request_count: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("1"),
    )
    prompt_tokens: Mapped[int] = mapped_column(
        BigInteger, nullable=False, server_default=text("0"),
    )
    completion_tokens: Mapped[int] = mapped_column(
        BigInteger, nullable=False, server_default=text("0"),
    )
    latency_ms: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0"),
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    error_code: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP(0)"),
    )
