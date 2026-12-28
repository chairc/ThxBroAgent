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

"""积分额度链解析、计费与分段扣减 Mixin。

承载 CreditService 内部的定价/模型倍率读取、活跃组织解析、额度链构建
（个人/组织/积分段与惰性过期）以及单轮分段扣减与流水落账辅助，
保持原有 UoW 调用顺序、账务规则与幂等语义。
"""
import logging
import math
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from app.domain.identity.models.organization import (
    OrganizationMemberStatus,
    OrganizationStatus,
)
from app.domain.ports.storage.uow import IUnitOfWork
from app.domain.subscription.models.credit import (
    CreditDirection,
    CreditGrant,
    CreditGrantStatus,
    CreditLedgerEntry,
    CreditSourceType,
    TurnBillingDetail,
    ceil_credit,
    normalize_credit,
)
from app.domain.subscription.models.plan import (
    Plan,
    Subscription,
)
from app.domain.subscription.services.credit_chain import (
    DEFAULT_TOKEN_RATE,
    INTEGRAL_SOURCES,
    SEGMENT_CREDITS,
    SEGMENT_ORG,
    SEGMENT_PERSONAL,
    is_grant_active,
    is_grant_expired,
    resolve_credit_chain,
    sort_grants_for_consumption,
)
from app.domain.subscription.services.credit_pricing import (
    normalize_pricing,
)

logger = logging.getLogger(__name__)

_CREDIT_PRICING_KEY = "credit_pricing"


def _utc_now_naive() -> datetime:
    """返回无时区 UTC 当前时间"""
    return datetime.now(timezone.utc).replace(tzinfo=None)


@dataclass
class _Segment:
    """链段位（组织段/个人段/积分段）"""

    source: str
    plan_key: Optional[str] = None
    plan_name: str = ""
    token_rate: Optional[int] = None
    grants: List[CreditGrant] = field(default_factory=list)
    period_start: Optional[datetime] = None
    period_end: Optional[datetime] = None

    @property
    def granted(self) -> float:
        """链段累计授予额度(各 grant 授予额度之和)"""
        return normalize_credit(sum(normalize_credit(grant.amount) for grant in self.grants))

    @property
    def consumed(self) -> float:
        """链段累计已消费额度(各 grant 已消费额度之和)"""
        return normalize_credit(sum(normalize_credit(grant.consumed) for grant in self.grants))

    @property
    def remaining(self) -> float:
        """链段剩余可用额度(各 grant 剩余额度之和)"""
        return normalize_credit(sum(normalize_credit(grant.remaining) for grant in self.grants))

    @property
    def status(self) -> str:
        """链段状态: 剩余额度大于 0 为 active，否则为 exhausted"""
        return "active" if self.remaining > 0 else "exhausted"


@dataclass
class _ChainContext:
    """用户额度链解析结果"""

    segments: List[_Segment]
    subscription_active: bool
    effective_until: Optional[datetime]
    period_start: Optional[datetime]
    org_id: Optional[str] = None


class CreditBillingMixin:
    """积分链解析、计费参数与分段扣减职责"""

    @staticmethod
    async def _resolve_active_org(uow: IUnitOfWork, user) -> Optional[Any]:
        """解析用户当前活跃且有效的组织（组织 active 且本人为 active 成员）

        Args:
            uow: 工作单元
            user: 用户领域模型
        """
        if not getattr(user, "active_org_id", None):
            return None
        org = await uow.organization.get_by_id(user.active_org_id)
        if org is None or org.status != OrganizationStatus.ACTIVE:
            return None
        member = await uow.organization.get_member(user.active_org_id, user.id)
        if member is None or member.status != OrganizationMemberStatus.ACTIVE:
            return None
        return org

    @staticmethod
    async def _resolve_model_charge(
            uow: IUnitOfWork, model_id: str, pricing: Dict[str, Any],
    ) -> Tuple[float, str, Optional[float]]:
        """解析模型积分消耗倍率、展示名称与模型级缓存权重（模型配置优先，其次全局定价配置）

        Args:
            uow: 工作单元
            model_id: 模型 ID
            pricing: 已规范化的全局定价配置

        Returns:
            (积分消耗倍率, 模型展示名称, 模型级缓存权重)；倍率 0 表示免费模型，
            缓存权重为 None 表示模型未配置
        """
        model_name = ""
        model_cached_weight: Optional[float] = None
        if model_id:
            llm_models = getattr(uow, "llm_model", None)
            if llm_models is not None:
                model = await llm_models.get(model_id)
                if model is not None:
                    model_name = (
                        getattr(model, "display_name", "")
                        or getattr(model, "model_name", "")
                        or ""
                    )
                    model_cached_weight = getattr(model, "cached_token_weight", None)
                    raw = (getattr(model, "params", None) or {}).get("credit_multiplier")
                    if (
                        isinstance(raw, (int, float))
                        and not isinstance(raw, bool)
                        and math.isfinite(raw)
                        and raw >= 0
                    ):
                        return float(raw), model_name, model_cached_weight
        multipliers = pricing.get("model_multipliers") or {}
        fallback = float(multipliers.get(model_id, multipliers.get("*", 1.0)))
        return fallback, model_name, model_cached_weight

    @staticmethod
    async def _load_pricing(uow: IUnitOfWork) -> Dict[str, Any]:
        """从系统设置读取定价配置并规范化

        Args:
            uow: 工作单元
        """
        try:
            settings = await uow.system_setting.get_all()
        except Exception as exc:
            logger.warning("load credit pricing failed, fallback to default: %s", exc)
            settings = {}
        return normalize_pricing(settings.get(_CREDIT_PRICING_KEY))

    async def _expire_due_grants(
            self, uow: IUnitOfWork,
            owner_type: str, owner_id: str,
            grants: List[CreditGrant],
    ) -> None:
        """惰性过期：把到期的 active 授予置为 expired 并写 expire 流水

        Args:
            uow: 工作单元
            owner_type: 归属主体类型
            owner_id: 归属主体 ID
            grants: 授予记录列表
        """
        now = _utc_now_naive()
        for grant in grants:
            if not is_grant_expired(grant, now):
                continue
            remaining = grant.remaining
            grant.status = CreditGrantStatus.EXPIRED
            grant.updated_at = now
            await uow.credit.save_grant(grant)
            if remaining > 0:
                await uow.credit.append_ledger(CreditLedgerEntry(
                    owner_type=owner_type,
                    owner_id=owner_id,
                    grant_id=grant.id,
                    plan_key=grant.plan_key,
                    direction=CreditDirection.EXPIRE,
                    amount=-remaining,
                    reason="period_expire",
                    balance_after=0,
                    created_at=now,
                ))

    @staticmethod
    def _plan_available(
            subscription: Subscription, plan: Optional[Plan], now: datetime,
    ) -> bool:
        """判断订阅与计划是否构成有效额度来源

        Args:
            subscription: 订阅
            plan: 计划
            now: 当前时间
        """
        if plan is None:
            return False
        monthly = normalize_credit((plan.entitlements or {}).get("credits.monthly") or 0)
        if monthly <= 0:
            return False
        if subscription.current_period_end is not None and now >= subscription.current_period_end:
            return False
        return True

    async def _build_plan_segment(
            self, uow: IUnitOfWork, owner_type: str, owner_id: str,
            current: datetime, source: str,
    ) -> Optional[_Segment]:
        """构建个人或组织套餐周期段（必要时自愈补发并过滤活跃 cycle grants）"""
        subscription = await uow.subscription.get_active_subscription(owner_type, owner_id)
        if subscription is None:
            return None
        plan = await uow.subscription.get_plan(subscription.plan_key)
        if not self._plan_available(subscription, plan, current):
            return None
        await self._grant_service.ensure_cycle_grant(
            uow, owner_type, owner_id, subscription, plan, now=current,
        )
        cycle_grants = [
            grant for grant in await uow.credit.list_grants(owner_type, owner_id)
            if grant.source == CreditSourceType.PLAN_CYCLE
            and grant.plan_key == plan.key
            and is_grant_active(grant, current)
        ]
        return _Segment(
            source=source,
            plan_key=plan.key,
            plan_name=plan.name,
            token_rate=int((plan.entitlements or {}).get("credits.token_rate") or 0) or None,
            grants=cycle_grants,
            period_start=subscription.started_at,
            period_end=subscription.current_period_end,
        )

    def _compose_chain_context(
            self, personal_segment: Optional[_Segment],
            org_segment: Optional[_Segment],
            credits_segment: Optional[_Segment],
            has_org: bool, org_attribution_id: Optional[str],
    ) -> _ChainContext:
        """按额度链顺序组合段位并计算订阅有效窗口与归属组织"""
        order = resolve_credit_chain(
            has_personal_plan=personal_segment is not None,
            has_credits=credits_segment is not None,
            has_org=has_org,
            has_org_plan=org_segment is not None,
        )
        by_name = {
            SEGMENT_ORG: org_segment,
            SEGMENT_PERSONAL: personal_segment,
            SEGMENT_CREDITS: credits_segment,
        }
        segments = [by_name[name] for name in order if by_name.get(name) is not None]
        plan_segments = [seg for seg in segments if seg.source != SEGMENT_CREDITS]
        effective_until = None
        period_start = None
        ends = [seg.period_end for seg in plan_segments if seg.period_end is not None]
        if ends:
            effective_until = min(ends)
        starts = [seg.period_start for seg in plan_segments if seg.period_start is not None]
        if starts:
            period_start = min(starts)
        return _ChainContext(
            segments=segments,
            subscription_active=bool(plan_segments),
            effective_until=effective_until,
            period_start=period_start,
            org_id=org_attribution_id,
        )

    async def _resolve_chain(
            self, uow: IUnitOfWork, user_id: str,
            now: Optional[datetime] = None,
    ) -> _ChainContext:
        """解析用户当前额度链（含自愈补发与惰性过期）

        Args:
            uow: 工作单元
            user_id: 用户 ID
            now: 当前时间
        """
        current = now or _utc_now_naive()
        user = await uow.user.get_by_id(user_id)
        if user is None:
            return _ChainContext([], False, None, None, None)

        user_grants = await uow.credit.list_grants("user", user_id)
        await self._expire_due_grants(uow, "user", user_id, user_grants)

        personal_segment = await self._build_plan_segment(
            uow, "user", user_id, current, SEGMENT_PERSONAL,
        )

        org_segment: Optional[_Segment] = None
        org_attribution_id: Optional[str] = None
        has_org = False
        org = await self._resolve_active_org(uow, user)
        if org is not None:
            has_org = True
            org_attribution_id = org.id
            org_grants = await uow.credit.list_grants("org", org.id)
            await self._expire_due_grants(uow, "org", org.id, org_grants)
            org_segment = await self._build_plan_segment(
                uow, "org", org.id, current, SEGMENT_ORG,
            )

        integral_grants = [
            grant for grant in user_grants
            if grant.source in INTEGRAL_SOURCES and is_grant_active(grant, current)
        ]
        credits_segment: Optional[_Segment] = None
        if integral_grants:
            credits_segment = _Segment(
                source=SEGMENT_CREDITS,
                plan_key=None,
                plan_name="",
                token_rate=None,
                grants=integral_grants,
            )

        return self._compose_chain_context(
            personal_segment, org_segment, credits_segment,
            has_org, org_attribution_id,
        )

    @staticmethod
    def _pick_model_multiplier(
            explicit: Optional[float], fallback: float,
    ) -> float:
        """优先采用调用方传入的合法倍率（非负有限数），否则回落配置倍率"""
        if (
            explicit is not None
            and math.isfinite(float(explicit))
            and float(explicit) >= 0
        ):
            return float(explicit)
        return fallback

    @staticmethod
    def _plan_grant_consumption(
            tokens_left: float, remaining: float, rate: int,
    ) -> Tuple[float, float, float]:
        """计算单笔 grant 应扣积分、消耗 token 与剩余 tokens（纯计算）"""
        covered = remaining * rate
        if tokens_left <= covered:
            due = max(0.01, ceil_credit(tokens_left / rate))
            used_tokens = tokens_left
            tokens_left = 0.0
        else:
            due = remaining
            used_tokens = covered
            tokens_left -= covered
        return due, used_tokens, tokens_left

    async def _append_consume_ledgers(
            self, uow: IUnitOfWork, grant: CreditGrant, due: float,
            user_id: str, session_id: Optional[str], now: datetime,
    ) -> None:
        """写入消费流水；组织共享池额外记成员视角流水"""
        await uow.credit.append_ledger(CreditLedgerEntry(
            owner_type=grant.owner_type,
            owner_id=grant.owner_id,
            grant_id=grant.id,
            plan_key=grant.plan_key,
            direction=CreditDirection.CONSUME,
            amount=-due,
            reason="chat_consume",
            ref_type="session",
            ref_id=session_id,
            balance_after=None,
            created_at=now,
        ))
        if grant.owner_type != "user":
            # 组织共享池消耗同时记一笔成员视角流水，保证成员可见本人消耗明细
            await uow.credit.append_ledger(CreditLedgerEntry(
                owner_type="user",
                owner_id=user_id,
                grant_id=grant.id,
                plan_key=grant.plan_key,
                direction=CreditDirection.CONSUME,
                amount=-due,
                reason="chat_consume",
                ref_type="session",
                ref_id=session_id,
                balance_after=None,
                created_at=now,
            ))

    async def _consume_chain_segments(
            self, uow: IUnitOfWork, context: _ChainContext, user_id: str,
            session_id: Optional[str], billable: float, model_mult: float,
            feature_mult: float, now: datetime,
    ) -> Tuple[float, List[TurnBillingDetail], float]:
        """按链段顺序逐笔扣减并写明细与流水，返回已扣积分、明细与未覆盖 tokens"""
        tokens_left = billable * model_mult * feature_mult
        total_consumed = 0.0
        details: List[TurnBillingDetail] = []
        for segment in context.segments:
            rate = int(segment.token_rate or DEFAULT_TOKEN_RATE)
            if rate <= 0:
                rate = DEFAULT_TOKEN_RATE
            for grant in sort_grants_for_consumption(segment.grants):
                if tokens_left <= 1e-9:
                    break
                remaining = normalize_credit(grant.remaining)
                if remaining <= 0:
                    continue
                due, used_tokens, tokens_left = self._plan_grant_consumption(
                    tokens_left, remaining, rate,
                )
                if due <= 0:
                    continue
                ok = await uow.credit.consume_grant(grant.id, due)
                if not ok:
                    continue
                total_consumed = normalize_credit(total_consumed + due)
                details.append(TurnBillingDetail(
                    segment=segment.source,
                    owner_type=grant.owner_type,
                    owner_id=grant.owner_id,
                    grant_id=grant.id,
                    plan_key=grant.plan_key,
                    token_rate=rate,
                    tokens=round(used_tokens, 4),
                    credits=due,
                ))
                await self._append_consume_ledgers(
                    uow, grant, due, user_id, session_id, now,
                )
            if tokens_left <= 1e-9:
                break
        return total_consumed, details, tokens_left

    async def _resolve_consume_scope(
            self, uow: IUnitOfWork, user, user_id: str,
            credits_on: bool, exempt: bool,
    ) -> Tuple[Optional[_ChainContext], Optional[str]]:
        """解析本轮结算的组织归属与额度链（豁免/仅用量/扣减三种口径）"""
        if exempt:
            org = await self._resolve_active_org(uow, user)
            return None, org.id if org is not None else None
        if credits_on:
            context = await self._resolve_chain(uow, user_id)
            return context, context.org_id
        org = (
            await self._resolve_active_org(uow, user)
            if user is not None else None
        )
        return None, org.id if org is not None else None

    async def _record_credit_overflow(
            self, uow: IUnitOfWork, user_id: str, session_id: Optional[str],
            tokens_left: float, now: datetime,
    ) -> None:
        """记录未覆盖 token 超额告警与零额度 overflow 流水"""
        logger.warning(
            "credit overflow: user=%s session=%s uncovered_tokens=%.2f",
            user_id, session_id, tokens_left,
        )
        await uow.credit.append_ledger(CreditLedgerEntry(
            owner_type="user",
            owner_id=user_id,
            grant_id=None,
            plan_key=None,
            direction=CreditDirection.CONSUME,
            amount=0.0,
            reason="overflow",
            ref_type="session",
            ref_id=session_id,
            balance_after=0.0,
            created_at=now,
        ))
