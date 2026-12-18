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

"""基于 Postgres 的积分额度仓储实现。"""
from datetime import datetime
from typing import List, Optional, Tuple

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.subscription.models.credit import (
    CreditGrant,
    CreditLedgerEntry,
    CreditSourceType,
    TurnUsageRecord,
    TurnUsageSummary,
)
from app.domain.subscription.repositories.credit_repository import CreditRepository
from app.infrastructure.persistence.subscription.models.credit import (
    CreditGrantModel,
    CreditLedgerModel,
    LLMTurnUsageModel,
)


class DBCreditRepository(CreditRepository):
    """积分额度数据库仓储"""

    def __init__(self, db_session: AsyncSession) -> None:
        self.db_session = db_session

    async def list_grants(self, owner_type: str, owner_id: str) -> List[CreditGrant]:
        """查询主体的全部额度授予记录

        Args:
            owner_type: 归属主体类型（user/org）
            owner_id: 归属主体 ID
        """
        stmt = (
            select(CreditGrantModel)
            .where(
                CreditGrantModel.owner_type == owner_type,
                CreditGrantModel.owner_id == owner_id,
            )
            .order_by(CreditGrantModel.created_at.asc(), CreditGrantModel.id.asc())
        )
        records = (await self.db_session.execute(stmt)).scalars().all()
        return [record.to_domain() for record in records]

    async def get_grant(self, grant_id: str) -> Optional[CreditGrant]:
        """按 ID 查询额度授予记录

        Args:
            grant_id: 授予记录 ID
        """
        record = await self.db_session.get(CreditGrantModel, grant_id)
        return record.to_domain() if record is not None else None

    async def find_cycle_grant(
            self, owner_type: str, owner_id: str,
            plan_key: str, period_start: Optional[datetime] = None,
    ) -> Optional[CreditGrant]:
        """按唯一键查询周期额度授予记录

        Args:
            owner_type: 归属主体类型
            owner_id: 归属主体 ID
            plan_key: 计划标识
            period_start: 周期开始时间
        """
        stmt = select(CreditGrantModel).where(
            CreditGrantModel.owner_type == owner_type,
            CreditGrantModel.owner_id == owner_id,
            CreditGrantModel.plan_key == plan_key,
            CreditGrantModel.source == CreditSourceType.PLAN_CYCLE.value,
        )
        if period_start is None:
            stmt = stmt.where(CreditGrantModel.period_start.is_(None))
        else:
            stmt = stmt.where(CreditGrantModel.period_start == period_start)
        record = (await self.db_session.execute(stmt)).scalar_one_or_none()
        return record.to_domain() if record is not None else None

    async def save_grant(self, grant: CreditGrant) -> None:
        """保存额度授予记录（不存在则新建，存在则更新）

        Args:
            grant: 额度授予领域模型
        """
        record = await self.db_session.get(CreditGrantModel, grant.id)
        if record is None:
            self.db_session.add(CreditGrantModel(
                id=grant.id,
                owner_type=grant.owner_type,
                owner_id=grant.owner_id,
                source=grant.source.value,
                plan_key=grant.plan_key,
                source_ref=grant.source_ref,
                amount=grant.amount,
                consumed=grant.consumed,
                period_start=grant.period_start,
                period_end=grant.period_end,
                status=grant.status.value,
            ))
            return
        record.source = grant.source.value
        record.plan_key = grant.plan_key
        record.source_ref = grant.source_ref
        record.amount = grant.amount
        record.consumed = grant.consumed
        record.period_start = grant.period_start
        record.period_end = grant.period_end
        record.status = grant.status.value

    async def consume_grant(self, grant_id: str, amount: float) -> bool:
        """原子条件扣减（不允许超过授予额度）

        Args:
            grant_id: 授予记录 ID
            amount: 扣减数量（>0，支持两位小数）

        Returns:
            是否扣减成功；失败表示该授予已耗尽或不可用
        """
        if amount <= 0:
            return True
        result = await self.db_session.execute(
            update(CreditGrantModel)
            .where(
                CreditGrantModel.id == grant_id,
                CreditGrantModel.status == "active",
                CreditGrantModel.consumed + amount <= CreditGrantModel.amount,
            )
            .values(consumed=CreditGrantModel.consumed + amount)
        )
        return (result.rowcount or 0) > 0

    async def list_ledger(
            self, owner_type: str, owner_id: str,
            limit: int = 20, offset: int = 0,
    ) -> Tuple[List[CreditLedgerEntry], int]:
        """分页查询流水

        Args:
            owner_type: 归属主体类型
            owner_id: 归属主体 ID
            limit: 每页数量
            offset: 偏移量
        """
        base = select(CreditLedgerModel).where(
            CreditLedgerModel.owner_type == owner_type,
            CreditLedgerModel.owner_id == owner_id,
        )
        total_stmt = select(func.count()).select_from(base.subquery())
        total = int((await self.db_session.execute(total_stmt)).scalar_one() or 0)
        stmt = (
            base.order_by(CreditLedgerModel.created_at.desc(), CreditLedgerModel.id.desc())
            .limit(max(1, limit))
            .offset(max(0, offset))
        )
        records = (await self.db_session.execute(stmt)).scalars().all()
        return [record.to_domain() for record in records], total

    async def append_ledger(self, entry: CreditLedgerEntry) -> None:
        """追加流水记录

        Args:
            entry: 流水领域模型
        """
        self.db_session.add(CreditLedgerModel(
            id=entry.id,
            owner_type=entry.owner_type,
            owner_id=entry.owner_id,
            grant_id=entry.grant_id,
            plan_key=entry.plan_key,
            direction=entry.direction.value,
            amount=entry.amount,
            reason=entry.reason,
            ref_type=entry.ref_type,
            ref_id=entry.ref_id,
            balance_after=entry.balance_after,
            created_at=entry.created_at,
        ))

    async def delete_by_owner(self, owner_type: str, owner_id: str) -> None:
        """删除主体的全部额度与流水

        Args:
            owner_type: 归属主体类型
            owner_id: 归属主体 ID
        """
        await self.db_session.execute(
            delete(CreditGrantModel).where(
                CreditGrantModel.owner_type == owner_type,
                CreditGrantModel.owner_id == owner_id,
            ),
        )
        await self.db_session.execute(
            delete(CreditLedgerModel).where(
                CreditLedgerModel.owner_type == owner_type,
                CreditLedgerModel.owner_id == owner_id,
            ),
        )

    async def save_turn_usage(self, record: TurnUsageRecord) -> None:
        """保存单轮 token 统计与扣费明细

        Args:
            record: 单轮明细领域模型
        """
        self.db_session.add(LLMTurnUsageModel(
            id=record.id,
            user_id=record.user_id,
            org_id=record.org_id,
            session_id=record.session_id,
            model_id=record.model_id,
            model_name=record.model_name,
            feature=record.feature,
            request_count=record.request_count,
            prompt_tokens=record.prompt_tokens,
            cached_tokens=record.cached_tokens,
            completion_tokens=record.completion_tokens,
            billable_tokens=record.billable_tokens,
            credit_multiplier=record.credit_multiplier,
            credits_consumed=record.credits_consumed,
            overflow_tokens=record.overflow_tokens,
            billing_detail=[detail.model_dump() for detail in record.billing_detail],
            created_at=record.created_at or datetime.now(),
        ))
        await self.db_session.flush()

    @staticmethod
    def _turn_usage_filters(user_id: Optional[str], org_id: Optional[str]) -> list:
        """构造单轮明细查询过滤条件

        Args:
            user_id: 用户 ID 过滤
            org_id: 组织 ID 过滤
        """
        filters = []
        if user_id:
            filters.append(LLMTurnUsageModel.user_id == user_id)
        if org_id:
            filters.append(LLMTurnUsageModel.org_id == org_id)
        return filters

    async def list_turn_usage(
            self, *,
            user_id: Optional[str] = None,
            org_id: Optional[str] = None,
            limit: int = 20,
            offset: int = 0,
    ) -> Tuple[List[TurnUsageRecord], int]:
        """按用户或组织维度分页查询单轮明细

        Args:
            user_id: 用户 ID 过滤
            org_id: 组织 ID 过滤
            limit: 每页数量
            offset: 偏移量
        """
        filters = self._turn_usage_filters(user_id, org_id)
        count_stmt = select(func.count()).select_from(LLMTurnUsageModel).where(*filters)
        total = int((await self.db_session.execute(count_stmt)).scalar_one() or 0)
        stmt = (
            select(LLMTurnUsageModel)
            .where(*filters)
            .order_by(
                LLMTurnUsageModel.created_at.desc(),
                LLMTurnUsageModel.id.desc(),
            )
            .limit(max(1, limit))
            .offset(max(0, offset))
        )
        records = (await self.db_session.execute(stmt)).scalars().all()
        return [record.to_domain() for record in records], total

    async def summarize_turn_usage(
            self, *,
            user_id: Optional[str] = None,
            org_id: Optional[str] = None,
    ) -> TurnUsageSummary:
        """按用户或组织维度汇总 token 与积分消耗

        Args:
            user_id: 用户 ID 过滤
            org_id: 组织 ID 过滤
        """
        filters = self._turn_usage_filters(user_id, org_id)
        stmt = (
            select(
                func.count(LLMTurnUsageModel.id),
                func.coalesce(func.sum(LLMTurnUsageModel.prompt_tokens), 0),
                func.coalesce(func.sum(LLMTurnUsageModel.cached_tokens), 0),
                func.coalesce(func.sum(LLMTurnUsageModel.completion_tokens), 0),
                func.coalesce(func.sum(LLMTurnUsageModel.credits_consumed), 0),
            )
            .where(*filters)
        )
        row = (await self.db_session.execute(stmt)).one()
        prompt_tokens = int(row[1] or 0)
        completion_tokens = int(row[3] or 0)
        return TurnUsageSummary(
            turn_count=int(row[0] or 0),
            prompt_tokens=prompt_tokens,
            cached_tokens=int(row[2] or 0),
            completion_tokens=completion_tokens,
            total_tokens=prompt_tokens + completion_tokens,
            credits_consumed=float(row[4] or 0),
        )
