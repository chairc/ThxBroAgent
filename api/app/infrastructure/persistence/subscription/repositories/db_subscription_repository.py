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

"""基于 Postgres 的订阅仓储实现。"""
from datetime import datetime, timezone
import logging
from typing import Any, Dict, List, Optional

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.subscription.models.plan import Plan, Subscription
from app.domain.subscription.repositories.subscription_repository import SubscriptionRepository
from app.infrastructure.persistence.subscription.models.plan import (
    PlanEntitlementModel,
    PlanModel,
    SubscriptionModel,
)

logger = logging.getLogger(__name__)


def _value_type_of(value: Any) -> str:
    """按 Python 值推断权益类型"""
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, int):
        return "int"
    return "string"


class DBSubscriptionRepository(SubscriptionRepository):
    """订阅数据库仓储"""

    def __init__(self, db_session: AsyncSession) -> None:
        self.db_session = db_session

    async def list_plans(self) -> List[Plan]:
        """查询全部计划（含权益，按 rank 升序）"""
        stmt = select(PlanModel).order_by(PlanModel.rank.asc(), PlanModel.uuid.asc())
        records = (await self.db_session.execute(stmt)).scalars().all()
        entitlement_map = await self._entitlement_map([record.uuid for record in records])
        return [
            record.to_domain(entitlement_map.get(record.uuid, {}))
            for record in records
        ]

    async def get_plan(self, plan_key: str) -> Optional[Plan]:
        """按 key 查询计划（含权益）

        Args:
            plan_key: 计划标识
        """
        record = await self.db_session.get(PlanModel, plan_key)
        if record is None:
            return None
        entitlement_map = await self._entitlement_map([record.uuid])
        return record.to_domain(entitlement_map.get(record.uuid, {}))

    async def get_default_plan(self) -> Optional[Plan]:
        """查询默认计划（is_default=true）"""
        stmt = select(PlanModel).where(PlanModel.is_default.is_(True))
        record = (await self.db_session.execute(stmt)).scalar_one_or_none()
        if record is None:
            return None
        entitlement_map = await self._entitlement_map([record.uuid])
        return record.to_domain(entitlement_map.get(record.uuid, {}))

    async def save_plan(self, plan: Plan) -> None:
        """保存计划（不存在则新建，权益全量覆盖）

        Args:
            plan: 计划对象
        """
        record = await self.db_session.get(PlanModel, plan.key)
        if record is None:
            self.db_session.add(PlanModel(
                uuid=plan.key,
                name=plan.name,
                rank=plan.rank,
                description=plan.description,
                is_default=plan.is_default,
                is_public=plan.is_public,
                status=plan.status,
                scope=plan.scope,
            ))
            # 先落 plans 行，保证后续权益插入满足外键约束
            await self.db_session.flush()
        else:
            record.name = plan.name
            record.rank = plan.rank
            record.description = plan.description
            record.is_default = plan.is_default
            record.is_public = plan.is_public
            record.status = plan.status
            record.scope = plan.scope

        await self.db_session.execute(
            delete(PlanEntitlementModel).where(PlanEntitlementModel.plan_uuid == plan.key)
        )
        if plan.entitlements:
            self.db_session.add_all([
                PlanEntitlementModel(
                    plan_uuid=plan.key,
                    entitlement_key=key,
                    value_type=_value_type_of(value),
                    value_json=value,
                )
                for key, value in sorted(plan.entitlements.items())
            ])
        # 及时刷新以在业务层暴露约束错误，避免延迟到 UoW 提交阶段
        await self.db_session.flush()

    async def delete_plan(self, plan_key: str) -> None:
        """删除计划（权益通过外键级联删除）

        Args:
            plan_key: 计划标识
        """
        await self.db_session.execute(
            delete(PlanModel).where(PlanModel.uuid == plan_key)
        )
        await self.db_session.flush()

    async def count_plan_subscriptions(self, plan_key: str) -> int:
        """统计引用某计划的订阅记录数（含历史记录）

        Args:
            plan_key: 计划标识
        """
        stmt = select(func.count()).select_from(SubscriptionModel).where(
            SubscriptionModel.plan_uuid == plan_key,
        )
        return int((await self.db_session.execute(stmt)).scalar_one())

    async def get_active_subscription(
        self, subject_type: str, subject_id: str,
    ) -> Optional[Subscription]:
        """查询主体当前生效订阅

        Args:
            subject_type: 主体类型（user/org）
            subject_id: 主体 ID
        """
        stmt = select(SubscriptionModel).where(
            SubscriptionModel.subject_type == subject_type,
            SubscriptionModel.subject_id == subject_id,
            SubscriptionModel.status == "active",
        )
        record = (await self.db_session.execute(stmt)).scalar_one_or_none()
        return record.to_domain() if record is not None else None

    async def list_active_plan_keys(
        self, subject_type: str, subject_ids: List[str],
    ) -> Dict[str, str]:
        """批量查询主体的生效计划

        Args:
            subject_type: 主体类型（user/org）
            subject_ids: 主体 ID 列表
        """
        unique_ids = sorted({subject_id for subject_id in subject_ids if subject_id})
        if not unique_ids:
            return {}
        stmt = select(
            SubscriptionModel.subject_id, SubscriptionModel.plan_uuid,
        ).where(
            SubscriptionModel.subject_type == subject_type,
            SubscriptionModel.subject_id.in_(unique_ids),
            SubscriptionModel.status == "active",
        )
        rows = (await self.db_session.execute(stmt)).all()
        return {subject_id: plan_uuid for subject_id, plan_uuid in rows}

    async def save_subscription(self, subscription: Subscription) -> None:
        """保存订阅（同主体旧 active 记录置为 canceled）

        Args:
            subscription: 订阅对象
        """
        await self.db_session.execute(
            update(SubscriptionModel)
            .where(
                SubscriptionModel.subject_type == subscription.subject_type.value,
                SubscriptionModel.subject_id == subscription.subject_id,
                SubscriptionModel.status == "active",
                SubscriptionModel.id != subscription.id,
            )
            .values(status="canceled")
        )
        record = await self.db_session.get(SubscriptionModel, subscription.id)
        if record is None:
            self.db_session.add(SubscriptionModel(
                id=subscription.id,
                subject_type=subscription.subject_type.value,
                subject_id=subscription.subject_id,
                plan_uuid=subscription.plan_key,
                status=subscription.status.value,
                started_at=subscription.started_at or datetime.now(timezone.utc).replace(tzinfo=None),
                current_period_end=subscription.current_period_end,
                created_by=subscription.created_by,
            ))
            return
        record.plan_uuid = subscription.plan_key
        record.status = subscription.status.value
        record.current_period_end = subscription.current_period_end

    async def list_active_subject_types(self, plan_key: str) -> List[str]:
        """查询引用某计划的生效订阅主体类型（去重）

        Args:
            plan_key: 计划标识
        """
        stmt = select(SubscriptionModel.subject_type).where(
            SubscriptionModel.plan_uuid == plan_key,
            SubscriptionModel.status == "active",
        ).distinct()
        rows = (await self.db_session.execute(stmt)).all()
        return [row[0] for row in rows]

    async def delete_by_subject(self, subject_type: str, subject_id: str) -> None:
        """删除主体的全部订阅记录（含历史；用于主体被删除时清理）

        Args:
            subject_type: 主体类型（user/org）
            subject_id: 主体 ID
        """
        await self.db_session.execute(
            delete(SubscriptionModel).where(
                SubscriptionModel.subject_type == subject_type,
                SubscriptionModel.subject_id == subject_id,
            ),
        )

    async def _entitlement_map(self, plan_keys: List[str]) -> Dict[str, Dict[str, Any]]:
        """批量查询计划权益

        Args:
            plan_keys: 计划标识列表
        """
        unique_keys = sorted({key for key in plan_keys if key})
        if not unique_keys:
            return {}
        stmt = select(
            PlanEntitlementModel.plan_uuid,
            PlanEntitlementModel.entitlement_key,
            PlanEntitlementModel.value_json,
        ).where(PlanEntitlementModel.plan_uuid.in_(unique_keys))
        rows = (await self.db_session.execute(stmt)).all()
        result: Dict[str, Dict[str, Any]] = {}
        for plan_uuid, entitlement_key, value in rows:
            result.setdefault(plan_uuid, {})[entitlement_key] = value
        return result
