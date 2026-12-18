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

"""订阅计划、计划权益与订阅 ORM 模型

计划只承载"能力与配额上限"（entitlements），不承载权限码；
订阅主体可以是用户或组织，同一主体同时只有一条 active 记录。
"""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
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


class PlanModel(Base):
    """订阅计划表"""
    __tablename__ = "plans"
    __table_args__ = (
        Index(
            "ux_plans_default", "is_default", unique=True,
            postgresql_where=text("is_default IS TRUE"),
        ),
        {"comment": "订阅计划表"},
    )

    uuid: Mapped[str] = mapped_column(
        String(36), nullable=False, primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    rank: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    description: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("''"),
    )
    is_default: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false"),
    )
    is_public: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true"),
    )
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'active'"),
    )
    scope: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'both'"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP(0)"),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False,
        onupdate=datetime.now,
        server_default=text("CURRENT_TIMESTAMP(0)"),
    )

    def to_domain(self, entitlements: dict[str, Any] | None = None) -> "Plan":
        """转换为计划领域模型

        Args:
            entitlements: 权益键值表（权益单独查询后回填）
        """
        from app.domain.subscription.models.plan import Plan
        return Plan(
            key=self.uuid,
            name=self.name,
            rank=self.rank,
            description=self.description or "",
            is_default=self.is_default,
            is_public=self.is_public,
            status=self.status,
            scope=self.scope,
            entitlements=dict(entitlements or {}),
            created_at=self.created_at,
            updated_at=self.updated_at,
        )


class PlanEntitlementModel(Base):
    """计划权益表

    `value_type` 决定 `value_json` 的读取方式（int/bool/string），
    由 `EntitlementResolver` 统一解析，禁止调用方直接猜测类型。
    """
    __tablename__ = "plan_entitlements"
    __table_args__ = ({"comment": "计划权益表"},)

    plan_uuid: Mapped[str] = mapped_column(
        String(36), ForeignKey("plans.uuid", ondelete="CASCADE"),
        nullable=False, primary_key=True,
    )
    entitlement_key: Mapped[str] = mapped_column(
        String(64), nullable=False, primary_key=True,
    )
    value_type: Mapped[str] = mapped_column(String(16), nullable=False)
    value_json: Mapped[Any] = mapped_column(JSONB, nullable=False)
    description: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("''"),
    )


class SubscriptionModel(Base):
    """订阅表（用户或组织）"""
    __tablename__ = "subscriptions"
    __table_args__ = (
        Index(
            "ux_subscriptions_active", "subject_type", "subject_id", unique=True,
            postgresql_where=text("status = 'active'"),
        ),
        {"comment": "订阅表"},
    )

    id: Mapped[str] = mapped_column(
        String(36), nullable=False, primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    subject_type: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    subject_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    plan_uuid: Mapped[str] = mapped_column(
        String(36), ForeignKey("plans.uuid", ondelete="RESTRICT"), nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'active'"),
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP(0)"),
    )
    current_period_end: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP(0)"),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False,
        onupdate=datetime.now,
        server_default=text("CURRENT_TIMESTAMP(0)"),
    )

    def to_domain(self) -> "Subscription":
        """转换为订阅领域模型"""
        from app.domain.subscription.models.plan import (
            Subscription,
            SubscriptionStatus,
            SubscriptionSubjectType,
        )
        return Subscription(
            id=self.id,
            subject_type=SubscriptionSubjectType(self.subject_type),
            subject_id=self.subject_id,
            plan_key=self.plan_uuid,
            status=SubscriptionStatus(self.status),
            started_at=self.started_at,
            current_period_end=self.current_period_end,
            created_by=self.created_by,
            created_at=self.created_at,
            updated_at=self.updated_at,
        )
