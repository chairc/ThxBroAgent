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

"""积分额度授予与流水 ORM 模型。"""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Index, Integer, Numeric, String, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.persistence.base import Base


class CreditGrantModel(Base):
    """积分额度授予表"""
    __tablename__ = "credit_grants"
    __table_args__ = (
        Index(
            "ux_credit_grants_plan_cycle",
            "owner_type", "owner_id", "plan_key", "period_start",
            unique=True,
            postgresql_where=text("source = 'plan_cycle'"),
        ),
        Index(
            "ux_credit_grants_source_ref",
            "owner_type", "owner_id", "source", "source_ref",
            unique=True,
            postgresql_where=text("source <> 'plan_cycle' AND source_ref IS NOT NULL"),
        ),
        Index(
            "ix_credit_grants_owner",
            "owner_type", "owner_id", "source", "status", "period_end",
        ),
        {"comment": "积分额度授予表"},
    )

    id: Mapped[str] = mapped_column(
        String(36), nullable=False, primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    owner_type: Mapped[str] = mapped_column(String(16), nullable=False)
    owner_id: Mapped[str] = mapped_column(String(255), nullable=False)
    source: Mapped[str] = mapped_column(String(24), nullable=False)
    plan_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    source_ref: Mapped[str | None] = mapped_column(String(128), nullable=True)
    amount: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, server_default=text("0"))
    consumed: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, server_default=text("0"))
    period_start: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    period_end: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'active'"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP(0)"),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False,
        onupdate=datetime.now,
        server_default=text("CURRENT_TIMESTAMP(0)"),
    )

    def to_domain(self) -> "CreditGrant":
        """转换为领域模型"""
        from app.domain.subscription.models.credit import (
            CreditGrant,
            CreditGrantStatus,
            CreditSourceType,
            normalize_credit,
        )
        return CreditGrant(
            id=self.id,
            owner_type=self.owner_type,
            owner_id=self.owner_id,
            source=CreditSourceType(self.source),
            plan_key=self.plan_key,
            source_ref=self.source_ref,
            amount=normalize_credit(self.amount),
            consumed=normalize_credit(self.consumed),
            period_start=self.period_start,
            period_end=self.period_end,
            status=CreditGrantStatus(self.status),
            created_at=self.created_at,
            updated_at=self.updated_at,
        )


class CreditLedgerModel(Base):
    """积分额度流水表"""
    __tablename__ = "credit_ledger"
    __table_args__ = (
        Index(
            "ix_credit_ledger_owner",
            "owner_type", "owner_id", "created_at",
        ),
        {"comment": "积分额度流水表"},
    )

    id: Mapped[str] = mapped_column(
        String(36), nullable=False, primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    owner_type: Mapped[str] = mapped_column(String(16), nullable=False)
    owner_id: Mapped[str] = mapped_column(String(255), nullable=False)
    grant_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    plan_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    direction: Mapped[str] = mapped_column(String(16), nullable=False)
    amount: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, server_default=text("0"))
    reason: Mapped[str] = mapped_column(
        String(64), nullable=False, server_default=text("''"),
    )
    ref_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    ref_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    balance_after: Mapped[float | None] = mapped_column(Numeric(14, 2), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP(0)"),
    )

    def to_domain(self) -> "CreditLedgerEntry":
        """转换为领域模型"""
        from app.domain.subscription.models.credit import (
            CreditDirection,
            CreditLedgerEntry,
            normalize_credit,
        )
        return CreditLedgerEntry(
            id=self.id,
            owner_type=self.owner_type,
            owner_id=self.owner_id,
            grant_id=self.grant_id,
            plan_key=self.plan_key,
            direction=CreditDirection(self.direction),
            amount=normalize_credit(self.amount),
            reason=self.reason,
            ref_type=self.ref_type,
            ref_id=self.ref_id,
            balance_after=(
                normalize_credit(self.balance_after)
                if self.balance_after is not None else None
            ),
            created_at=self.created_at,
        )


class LLMTurnUsageModel(Base):
    """单轮对话 token 统计与扣费明细表"""
    __tablename__ = "llm_turn_usage"
    __table_args__ = (
        Index("ix_llm_turn_usage_user_created", "user_id", "created_at"),
        Index("ix_llm_turn_usage_org_created", "org_id", "created_at"),
        Index("ix_llm_turn_usage_session_id", "session_id"),
        {"comment": "单轮对话 token 统计与扣费明细表"},
    )

    id: Mapped[str] = mapped_column(
        String(36), nullable=False, primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    user_id: Mapped[str] = mapped_column(String(255), nullable=False)
    org_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    session_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    model_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    model_name: Mapped[str] = mapped_column(
        String(255), nullable=False, server_default=text("''"),
    )
    feature: Mapped[str] = mapped_column(
        String(32), nullable=False, server_default=text("'chat'"),
    )
    request_count: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("1"),
    )
    prompt_tokens: Mapped[int] = mapped_column(
        BigInteger, nullable=False, server_default=text("0"),
    )
    cached_tokens: Mapped[int] = mapped_column(
        BigInteger, nullable=False, server_default=text("0"),
    )
    completion_tokens: Mapped[int] = mapped_column(
        BigInteger, nullable=False, server_default=text("0"),
    )
    billable_tokens: Mapped[float] = mapped_column(
        Numeric(16, 4), nullable=False, server_default=text("0"),
    )
    credit_multiplier: Mapped[float] = mapped_column(
        Numeric(12, 4), nullable=False, server_default=text("1"),
    )
    credits_consumed: Mapped[float] = mapped_column(
        Numeric(14, 2), nullable=False, server_default=text("0"),
    )
    overflow_tokens: Mapped[float] = mapped_column(
        Numeric(16, 4), nullable=False, server_default=text("0"),
    )
    billing_detail: Mapped[list] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP(0)"),
    )

    def to_domain(self) -> "TurnUsageRecord":
        """转换为领域模型"""
        from app.domain.subscription.models.credit import (
            TurnBillingDetail,
            TurnUsageRecord,
        )
        details = []
        for item in self.billing_detail or []:
            if isinstance(item, dict):
                details.append(TurnBillingDetail(**item))
        return TurnUsageRecord(
            id=self.id,
            user_id=self.user_id,
            org_id=self.org_id,
            session_id=self.session_id,
            model_id=self.model_id,
            model_name=self.model_name or "",
            feature=self.feature or "chat",
            request_count=int(self.request_count or 0),
            prompt_tokens=int(self.prompt_tokens or 0),
            cached_tokens=int(self.cached_tokens or 0),
            completion_tokens=int(self.completion_tokens or 0),
            billable_tokens=float(self.billable_tokens or 0),
            credit_multiplier=float(
                self.credit_multiplier if self.credit_multiplier is not None else 1
            ),
            credits_consumed=float(self.credits_consumed or 0),
            overflow_tokens=float(self.overflow_tokens or 0),
            billing_detail=details,
            created_at=self.created_at,
        )
