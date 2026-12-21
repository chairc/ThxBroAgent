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

"""订阅相关积分授予服务：注册赠送与套餐周期额度发放。"""
import logging
from datetime import datetime, timedelta, timezone
from typing import Callable, Optional

from app.application.errors.exceptions import BadRequestError
from app.core.features import is_credits_signup_gift_enabled
from app.core.i18n import localized
from app.domain.ports.storage.uow import IUnitOfWork
from app.domain.subscription.models.credit import (
    CreditDirection,
    CreditGrant,
    CreditGrantStatus,
    CreditLedgerEntry,
    CreditSourceType,
    normalize_credit,
)
from app.domain.subscription.models.plan import Plan, Subscription

logger = logging.getLogger(__name__)


def _utc_now_naive() -> datetime:
    """返回无时区 UTC 当前时间（与库内 naive 时间口径一致）"""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class SubscriptionGrantService:
    """套餐周期额度与注册赠送的授予服务"""

    def __init__(self, uow_factory: Callable[[], IUnitOfWork]) -> None:
        self._uow_factory = uow_factory

    async def grant_signup(self, user_id: str) -> None:
        """为新注册用户发放一次性赠送积分（失败仅告警，不阻断注册）

        Args:
            user_id: 新用户 ID
        """
        if not is_credits_signup_gift_enabled():
            return
        try:
            async with self._uow_factory() as uow:
                await self._grant_signup_in_uow(uow, user_id)
        except Exception as exc:
            logger.warning("signup credit grant failed (degraded, ignored): user=%s err=%s", user_id, exc)

    async def _grant_signup_in_uow(self, uow: IUnitOfWork, user_id: str) -> None:
        """在调用方事务内发放注册赠送积分

        Args:
            uow: 工作单元
            user_id: 新用户 ID
        """
        credit_repo = getattr(uow, "credit", None)
        if credit_repo is None:
            return
        plans = await uow.subscription.list_plans()
        candidates = [
            plan for plan in plans
            if plan.status == "active"
            and normalize_credit((plan.entitlements or {}).get("credits.signup_grant") or 0) > 0
        ]
        if not candidates:
            logger.warning("signup credit grant skipped: no plan with credits.signup_grant configured")
            return
        if len(candidates) > 1:
            logger.warning(
                "signup credit grant: multiple plans configured, picking highest rank: %s",
                [plan.key for plan in candidates],
            )
        plan = max(candidates, key=lambda item: (item.rank, item.key))
        amount = normalize_credit((plan.entitlements or {}).get("credits.signup_grant") or 0)
        valid_days = int((plan.entitlements or {}).get("credits.signup_valid_days") or 30)
        if valid_days <= 0:
            valid_days = 30
        source_ref = f"signup:{user_id}"
        existing = await credit_repo.list_grants("user", user_id)
        if any(
            grant.source == CreditSourceType.SIGNUP_GRANT and grant.source_ref == source_ref
            for grant in existing
        ):
            return
        now = _utc_now_naive()
        grant = CreditGrant(
            owner_type="user",
            owner_id=user_id,
            source=CreditSourceType.SIGNUP_GRANT,
            plan_key=plan.key,
            source_ref=source_ref,
            amount=amount,
            period_start=now,
            period_end=now + timedelta(days=valid_days),
            status=CreditGrantStatus.ACTIVE,
            created_at=now,
            updated_at=now,
        )
        await credit_repo.save_grant(grant)
        await credit_repo.append_ledger(CreditLedgerEntry(
            owner_type="user",
            owner_id=user_id,
            grant_id=grant.id,
            plan_key=plan.key,
            direction=CreditDirection.GRANT,
            amount=amount,
            reason="signup_grant",
            balance_after=amount,
            created_at=now,
        ))

    async def ensure_cycle_grant(
            self, uow: IUnitOfWork,
            owner_type: str, owner_id: str,
            subscription: Optional[Subscription],
            plan: Optional[Plan],
            now: Optional[datetime] = None,
    ) -> Optional[CreditGrant]:
        """确保当前订阅周期存在 plan_cycle 额度授予（幂等）

        Args:
            uow: 工作单元
            owner_type: 归属主体类型（user/org）
            owner_id: 归属主体 ID
            subscription: 生效订阅
            plan: 订阅计划
            now: 当前时间（缺省取当前 UTC）

        Returns:
            已存在或新建的周期授予；无周期额度时返回 None
        """
        if subscription is None or plan is None:
            return None
        credit_repo = getattr(uow, "credit", None)
        if credit_repo is None:
            return None
        monthly = normalize_credit((plan.entitlements or {}).get("credits.monthly") or 0)
        if monthly <= 0:
            return None
        current = now or _utc_now_naive()
        period_start = subscription.started_at or current
        period_end = subscription.current_period_end
        if period_end is not None and current >= period_end:
            return None
        existing = await credit_repo.find_cycle_grant(
            owner_type, owner_id, plan.key, period_start,
        )
        if existing is not None:
            return existing
        grant = CreditGrant(
            owner_type=owner_type,
            owner_id=owner_id,
            source=CreditSourceType.PLAN_CYCLE,
            plan_key=plan.key,
            amount=monthly,
            period_start=period_start,
            period_end=period_end,
            status=CreditGrantStatus.ACTIVE,
            created_at=current,
            updated_at=current,
        )
        await credit_repo.save_grant(grant)
        await credit_repo.append_ledger(CreditLedgerEntry(
            owner_type=owner_type,
            owner_id=owner_id,
            grant_id=grant.id,
            plan_key=plan.key,
            direction=CreditDirection.GRANT,
            amount=monthly,
            reason="plan_cycle",
            balance_after=monthly,
            created_at=current,
        ))
        return grant

    async def expire_cycle_grants(
            self, uow: IUnitOfWork,
            owner_type: str, owner_id: str,
            now: Optional[datetime] = None,
    ) -> int:
        """把主体全部生效中的周期额度置为过期并记账

        Args:
            uow: 工作单元
            owner_type: 归属主体类型（user/org）
            owner_id: 归属主体 ID
            now: 当前时间

        Returns:
            被过期的授予条数
        """
        current = now or _utc_now_naive()
        credit_repo = getattr(uow, "credit", None)
        if credit_repo is None:
            return 0
        expired = 0
        grants = await credit_repo.list_grants(owner_type, owner_id)
        for grant in grants:
            if (
                grant.source == CreditSourceType.PLAN_CYCLE
                and grant.status == CreditGrantStatus.ACTIVE
            ):
                remaining = grant.remaining
                grant.status = CreditGrantStatus.EXPIRED
                grant.updated_at = current
                await credit_repo.save_grant(grant)
                expired += 1
                if remaining > 0:
                    await credit_repo.append_ledger(CreditLedgerEntry(
                        owner_type=owner_type,
                        owner_id=owner_id,
                        grant_id=grant.id,
                        plan_key=grant.plan_key,
                        direction=CreditDirection.EXPIRE,
                        amount=-remaining,
                        reason="period_expire",
                        balance_after=0,
                        created_at=current,
                    ))
        return expired

    async def replace_cycle_grant(
            self, uow: IUnitOfWork,
            owner_type: str, owner_id: str,
            subscription: Optional[Subscription],
            plan: Optional[Plan],
            now: Optional[datetime] = None,
    ) -> Optional[CreditGrant]:
        """订阅分配/变更时替换周期额度：旧周期额度作废并记账，发放新周期额度

        Args:
            uow: 工作单元
            owner_type: 归属主体类型（user/org）
            owner_id: 归属主体 ID
            subscription: 新订阅
            plan: 新计划
            now: 当前时间
        """
        current = now or _utc_now_naive()
        await self.expire_cycle_grants(uow, owner_type, owner_id, now=current)
        return await self.ensure_cycle_grant(
            uow, owner_type, owner_id, subscription, plan, now=current,
        )

    async def validate_subscription_plan(
            self, uow: IUnitOfWork, plan_key: str, subject_type: str,
    ) -> Plan:
        """校验计划可用于指定主体类型（存在、启用、类别匹配）

        Args:
            uow: 工作单元
            plan_key: 计划标识
            subject_type: 主体类型（user/org）

        Raises:
            BadRequestError: 计划不存在、已停用或类别不匹配

        Returns:
            计划对象
        """
        plan = await uow.subscription.get_plan(plan_key)
        if not plan:
            raise BadRequestError(localized("Plan [{plan_key}] not found", plan_key=plan_key))
        if plan.status != "active":
            raise BadRequestError(localized("The plan is disabled"))
        expected = "organization" if subject_type == "org" else "personal"
        if plan.scope not in ("both", expected):
            raise BadRequestError(localized("Plan scope must match the subscription subject type"))
        return plan
