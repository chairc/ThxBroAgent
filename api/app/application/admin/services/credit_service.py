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

"""积分额度应用服务：链解析、预检、扣减、发放、调整与汇总。"""
import logging
import math
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple

from app.application.admin.base import iso_utc
from app.application.admin.services.subscription_grant_service import (
    SubscriptionGrantService,
)
from app.application.errors.exceptions import (
    BadRequestError,
    CreditsExhaustedError,
    CreditsUnavailableError,
    NotFoundError,
)
from app.core.features import is_credits_enabled, is_turn_usage_enabled
from app.core.i18n import localized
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
    TurnUsageRecord,
    ceil_credit,
    normalize_credit,
)
from app.domain.subscription.models.plan import (
    Plan,
    Subscription,
    SubscriptionStatus,
    SubscriptionSubjectType,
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
    resolve_cached_token_weight,
    validate_pricing,
)
from app.domain.subscription.services.plan_exemption import is_plan_exempt_user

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


class CreditService:
    """积分额度应用服务"""

    def __init__(
            self,
            uow_factory: Callable[[], IUnitOfWork],
            grant_service: Optional[SubscriptionGrantService] = None,
    ) -> None:
        self._uow_factory = uow_factory
        self._grant_service = grant_service or SubscriptionGrantService(uow_factory)

    # ==================== 定价配置 ====================

    async def get_pricing(self) -> Dict[str, Any]:
        """读取积分定价配置（未配置时返回默认值）"""
        async with self._uow_factory() as uow:
            return await self._load_pricing(uow)

    async def update_pricing(self, raw: Any, operator_id: Optional[str] = None) -> Dict[str, Any]:
        """保存积分定价配置

        Args:
            raw: 原始配置字典
            operator_id: 操作者 ID

        Raises:
            BadRequestError: 配置非法
        """
        try:
            pricing = validate_pricing(raw)
        except ValueError:
            raise BadRequestError(localized("The pricing configuration is invalid"))
        async with self._uow_factory() as uow:
            await uow.system_setting.upsert_many(
                {_CREDIT_PRICING_KEY: pricing}, updated_by=operator_id,
            )
        return pricing

    @staticmethod
    async def _resolve_active_org(uow: IUnitOfWork, user: Any) -> Optional[Any]:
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

    # ==================== 链解析 ====================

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

        personal_segment: Optional[_Segment] = None
        personal_sub = await uow.subscription.get_active_subscription("user", user_id)
        if personal_sub is not None:
            personal_plan = await uow.subscription.get_plan(personal_sub.plan_key)
            if self._plan_available(personal_sub, personal_plan, current):
                await self._grant_service.ensure_cycle_grant(
                    uow, "user", user_id, personal_sub, personal_plan, now=current,
                )
                cycle_grants = [
                    grant for grant in await uow.credit.list_grants("user", user_id)
                    if grant.source == CreditSourceType.PLAN_CYCLE
                    and grant.plan_key == personal_plan.key
                    and is_grant_active(grant, current)
                ]
                personal_segment = _Segment(
                    source=SEGMENT_PERSONAL,
                    plan_key=personal_plan.key,
                    plan_name=personal_plan.name,
                    token_rate=int((personal_plan.entitlements or {}).get("credits.token_rate") or 0) or None,
                    grants=cycle_grants,
                    period_start=personal_sub.started_at,
                    period_end=personal_sub.current_period_end,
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
            org_sub = await uow.subscription.get_active_subscription("org", org.id)
            if org_sub is not None:
                org_plan = await uow.subscription.get_plan(org_sub.plan_key)
                if self._plan_available(org_sub, org_plan, current):
                    await self._grant_service.ensure_cycle_grant(
                        uow, "org", org.id, org_sub, org_plan, now=current,
                    )
                    cycle_grants = [
                        grant for grant in await uow.credit.list_grants("org", org.id)
                        if grant.source == CreditSourceType.PLAN_CYCLE
                        and grant.plan_key == org_plan.key
                        and is_grant_active(grant, current)
                    ]
                    org_segment = _Segment(
                        source=SEGMENT_ORG,
                        plan_key=org_plan.key,
                        plan_name=org_plan.name,
                        token_rate=int((org_plan.entitlements or {}).get("credits.token_rate") or 0) or None,
                        grants=cycle_grants,
                        period_start=org_sub.started_at,
                        period_end=org_sub.current_period_end,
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

    # ==================== 预检与扣减 ====================

    async def precheck(
            self, user_id: str,
            *,
            model_id: str = "",
            model_multiplier: Optional[float] = None,
    ) -> None:
        """对话前额度校验（免费模型跳过额度阻断）

        Args:
            user_id: 用户 ID
            model_id: 本轮模型 ID（解析倍率用）
            model_multiplier: 已解析的模型倍率（0 表示免费模型）

        Raises:
            CreditsUnavailableError: 链为空（无套餐、无积分、无组织套餐）
            CreditsExhaustedError: 链非空但剩余为 0
        """
        if not is_credits_enabled():
            return
        async with self._uow_factory() as uow:
            user = await uow.user.get_by_id(user_id)
            if is_plan_exempt_user(user):
                return
            pricing = await self._load_pricing(uow)
            if (
                model_multiplier is not None
                and math.isfinite(float(model_multiplier))
                and float(model_multiplier) >= 0
            ):
                multiplier = float(model_multiplier)
            else:
                multiplier, _, _ = await self._resolve_model_charge(uow, model_id, pricing)
            if multiplier <= 0:
                return
            context = await self._resolve_chain(uow, user_id)
        if not context.segments:
            raise CreditsUnavailableError(localized(
                "No credit quota is available. Please upgrade your plan or top up credits.",
            ))
        total_remaining = sum(segment.remaining for segment in context.segments)
        if total_remaining <= 0:
            raise CreditsExhaustedError(localized(
                "Your plan and credit quota have been used up. Please upgrade your plan or top up credits.",
            ))

    async def consume(
            self, user_id: str,
            *,
            prompt_tokens: int,
            completion_tokens: int,
            cached_tokens: int = 0,
            model_id: str = "",
            feature: str = "chat",
            session_id: Optional[str] = None,
            model_multiplier: Optional[float] = None,
            request_count: int = 1,
            cached_token_weight: Optional[float] = None,
    ) -> float:
        """对话结算：按链序逐段扣减积分并落每轮 token 明细（不抛出阻断异常）

        Args:
            user_id: 用户 ID
            prompt_tokens: 输入 token
            completion_tokens: 输出 token
            cached_tokens: 缓存命中输入 token
            model_id: 模型 ID
            feature: 功能场景
            session_id: 会话 ID
            model_multiplier: 已解析的模型倍率（0 表示免费模型；缺省按模型/全局配置解析）
            request_count: 本轮模型调用次数
            cached_token_weight: 模型级缓存 token 权重（缺省按模型配置解析，非法值回落全局定价配置）

        Returns:
            实际扣减积分（最多两位小数）
        """
        credits_on = is_credits_enabled()
        usage_on = is_turn_usage_enabled()
        if not credits_on and not usage_on:
            return 0.0
        prompt = max(0, int(prompt_tokens or 0))
        completion = max(0, int(completion_tokens or 0))
        cached = max(0, min(int(cached_tokens or 0), prompt))
        async with self._uow_factory() as uow:
            pricing = await self._load_pricing(uow)
            config_mult, model_name, config_cached_weight = await self._resolve_model_charge(
                uow, model_id, pricing,
            )
            if (
                model_multiplier is not None
                and math.isfinite(float(model_multiplier))
                and float(model_multiplier) >= 0
            ):
                model_mult = float(model_multiplier)
            else:
                model_mult = config_mult
            feature_mult = float(pricing["feature_multipliers"].get(feature, 1.0))
            cache_ratio = cached / prompt if prompt > 0 else 0.0
            weight = resolve_cached_token_weight(
                cached_token_weight if cached_token_weight is not None else config_cached_weight,
                pricing,
            )
            billable = prompt * (1 - cache_ratio * (1 - weight)) + completion
            now = _utc_now_naive()
            user = await uow.user.get_by_id(user_id)
            exempt = is_plan_exempt_user(user)
            context: Optional[_ChainContext] = None
            org_id: Optional[str] = None
            if exempt:
                org = await self._resolve_active_org(uow, user)
                org_id = org.id if org is not None else None
            elif credits_on:
                context = await self._resolve_chain(uow, user_id)
                org_id = context.org_id
            else:
                org = (
                    await self._resolve_active_org(uow, user)
                    if user is not None else None
                )
                org_id = org.id if org is not None else None
            record = TurnUsageRecord(
                user_id=user_id,
                org_id=org_id,
                session_id=session_id,
                model_id=model_id or None,
                model_name=model_name,
                feature=feature,
                request_count=max(0, int(request_count or 0)),
                prompt_tokens=prompt,
                cached_tokens=cached,
                completion_tokens=completion,
                billable_tokens=round(billable, 4),
                credit_multiplier=round(model_mult, 4),
                created_at=now,
            )
            if exempt:
                if usage_on:
                    await uow.credit.save_turn_usage(record)
                return 0.0
            if not credits_on:
                if usage_on:
                    await uow.credit.save_turn_usage(record)
                return 0.0
            if billable <= 0 or model_mult <= 0:
                if usage_on:
                    await uow.credit.save_turn_usage(record)
                return 0.0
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
                    covered = remaining * rate
                    if tokens_left <= covered:
                        due = max(0.01, ceil_credit(tokens_left / rate))
                        used_tokens = tokens_left
                        tokens_left = 0.0
                    else:
                        due = remaining
                        used_tokens = covered
                        tokens_left -= covered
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
                if tokens_left <= 1e-9:
                    break
            record.billing_detail = details
            record.credits_consumed = total_consumed
            if tokens_left > 1e-9:
                record.overflow_tokens = round(tokens_left, 4)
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
            if usage_on:
                await uow.credit.save_turn_usage(record)
            return normalize_credit(total_consumed)

    # ==================== 发放、调整与查询 ====================

    async def grant(
            self, *,
            owner_type: str, owner_id: str, amount: float,
            reason: str = "admin_grant",
            plan_key: Optional[str] = None,
            period_start: Optional[datetime] = None,
            period_end: Optional[datetime] = None,
            source: CreditSourceType = CreditSourceType.ADMIN_GRANT,
            source_ref: Optional[str] = None,
    ) -> Dict[str, Any]:
        """管理员发放额度

        Args:
            owner_type: 归属主体类型（user/org）
            owner_id: 归属主体 ID
            amount: 发放数量（>0）
            reason: 发放原因
            plan_key: 关联计划（可空）
            period_start: 生效开始时间
            period_end: 生效结束时间（空=永久）
            source: 来源类型
            source_ref: 幂等外部引用
        """
        if owner_type not in ("user", "org"):
            raise BadRequestError("Invalid credit owner type")
        normalized_amount = normalize_credit(amount)
        if normalized_amount <= 0:
            raise BadRequestError(localized("Credit amount must be greater than 0"))
        async with self._uow_factory() as uow:
            if owner_type == "user":
                if not await uow.user.get_by_id(owner_id):
                    raise BadRequestError(localized("User [{user_id}] not found", user_id=owner_id))
            else:
                if not await uow.organization.get_by_id(owner_id):
                    raise BadRequestError(localized("Organization [{org_id}] not found", org_id=owner_id))
            existing = await uow.credit.list_grants(owner_type, owner_id)
            if source_ref and any(grant.source_ref == source_ref for grant in existing):
                matched = next(grant for grant in existing if grant.source_ref == source_ref)
                return {
                    "grant_id": matched.id,
                    "granted": normalize_credit(matched.amount),
                    "remaining": normalize_credit(sum(
                        item.remaining for item in existing
                        if item.status == CreditGrantStatus.ACTIVE
                    )),
                    "period_start": iso_utc(matched.period_start),
                    "period_end": iso_utc(matched.period_end),
                }
            now = _utc_now_naive()
            start = period_start or now
            grant = CreditGrant(
                owner_type=owner_type,
                owner_id=owner_id,
                source=source,
                plan_key=plan_key,
                source_ref=source_ref,
                amount=normalized_amount,
                period_start=start,
                period_end=period_end,
                status=CreditGrantStatus.ACTIVE,
                created_at=now,
                updated_at=now,
            )
            await uow.credit.save_grant(grant)
            await uow.credit.append_ledger(CreditLedgerEntry(
                owner_type=owner_type,
                owner_id=owner_id,
                grant_id=grant.id,
                plan_key=plan_key,
                direction=CreditDirection.GRANT,
                amount=normalized_amount,
                reason=reason,
                balance_after=None,
                created_at=now,
            ))
            remaining = normalize_credit(sum(
                item.remaining for item in await uow.credit.list_grants(owner_type, owner_id)
                if item.status == CreditGrantStatus.ACTIVE and is_grant_active(item, now)
            ))
            return {
                "grant_id": grant.id,
                "granted": normalized_amount,
                "remaining": remaining,
                "period_start": iso_utc(start),
                "period_end": iso_utc(period_end),
            }

    async def adjust(
            self, *,
            owner_type: str, owner_id: str, amount: float,
            reason: str = "", source_ref: Optional[str] = None,
    ) -> Dict[str, Any]:
        """管理员调整额度（正数发放，负数回收，仅回收积分段）

        Args:
            owner_type: 归属主体类型
            owner_id: 归属主体 ID
            amount: 正数发放 / 负数回收
            reason: 调整原因
            source_ref: 幂等外部引用
        """
        if owner_type not in ("user", "org"):
            raise BadRequestError("Invalid credit owner type")
        normalized_amount = normalize_credit(amount)
        if normalized_amount == 0:
            raise BadRequestError("Credit adjustment amount must not be 0")
        if normalized_amount > 0:
            result = await self.grant(
                owner_type=owner_type,
                owner_id=owner_id,
                amount=normalized_amount,
                reason=reason or "admin_grant",
                source=CreditSourceType.ADMIN_GRANT,
                source_ref=source_ref,
            )
            return {"adjusted": normalized_amount, "balance_after": result["remaining"]}
        needed = normalize_credit(-normalized_amount)
        async with self._uow_factory() as uow:
            now = _utc_now_naive()
            grants = await uow.credit.list_grants(owner_type, owner_id)
            await self._expire_due_grants(uow, owner_type, owner_id, grants)
            available = [
                grant for grant in grants
                if grant.source in INTEGRAL_SOURCES
                and is_grant_active(grant, now)
                and grant.remaining > 0
            ]
            total_available = normalize_credit(sum(grant.remaining for grant in available))
            if total_available < needed:
                raise BadRequestError(localized("Insufficient credit balance for adjustment"))
            remaining_to_take = needed
            for grant in sort_grants_for_consumption(available):
                if remaining_to_take <= 0:
                    break
                take = normalize_credit(min(normalize_credit(grant.remaining), remaining_to_take))
                if await uow.credit.consume_grant(grant.id, take):
                    remaining_to_take = normalize_credit(remaining_to_take - take)
                    await uow.credit.append_ledger(CreditLedgerEntry(
                        owner_type=owner_type,
                        owner_id=owner_id,
                        grant_id=grant.id,
                        plan_key=grant.plan_key,
                        direction=CreditDirection.ADJUST,
                        amount=-take,
                        reason=reason or "admin_adjust",
                        balance_after=None,
                        created_at=now,
                    ))
            balance = normalize_credit(sum(
                item.remaining for item in await uow.credit.list_grants(owner_type, owner_id)
                if item.status == CreditGrantStatus.ACTIVE and is_grant_active(item, now)
            ))
            return {"adjusted": -needed, "balance_after": balance}

    async def summary(self, user_id: str) -> Dict[str, Any]:
        """用户视角额度摘要

        Args:
            user_id: 用户 ID
        """
        async with self._uow_factory() as uow:
            user = await uow.user.get_by_id(user_id)
            if not user:
                return self._empty_summary()
            exempt = is_plan_exempt_user(user)
            context = await self._resolve_chain(uow, user_id)
            sources = []
            for segment in context.segments:
                sources.append({
                    "source": segment.source,
                    "label": segment.plan_name or segment.plan_key or segment.source,
                    "plan_key": segment.plan_key,
                    "plan_name": segment.plan_name,
                    "status": segment.status,
                    "granted": segment.granted,
                    "consumed": segment.consumed,
                    "remaining": segment.remaining,
                    "period_start": iso_utc(segment.period_start),
                    "period_end": iso_utc(segment.period_end),
                    "valid_until": iso_utc(segment.period_end),
                })
            total_granted = normalize_credit(sum(segment.granted for segment in context.segments))
            total_consumed = normalize_credit(sum(segment.consumed for segment in context.segments))
            total_remaining = normalize_credit(sum(segment.remaining for segment in context.segments))
            can_chat = exempt or total_remaining > 0
            block_reason = None
            if not can_chat:
                block_reason = "exhausted" if context.segments else "no_credit"
            return {
                "sources": sources,
                "total_granted": total_granted,
                "total_consumed": total_consumed,
                "total_remaining": total_remaining,
                "can_chat": can_chat,
                "block_reason": block_reason,
                "subscription_status": "active" if context.subscription_active else "none",
                "effective_until": iso_utc(context.effective_until),
                "period_start": iso_utc(context.period_start),
                "period_end": iso_utc(context.effective_until),
                "plan_exempt": exempt,
            }

    @staticmethod
    def _empty_summary() -> Dict[str, Any]:
        """空摘要（用户不存在时）"""
        return {
            "sources": [],
            "total_granted": 0.0,
            "total_consumed": 0.0,
            "total_remaining": 0.0,
            "can_chat": False,
            "block_reason": "no_credit",
            "subscription_status": "none",
            "effective_until": None,
            "period_start": None,
            "period_end": None,
            "plan_exempt": False,
        }

    async def list_ledger(
            self, user_id: str, page: int = 1, page_size: int = 20,
    ) -> Dict[str, Any]:
        """用户积分流水（仅本人）

        Args:
            user_id: 用户 ID
            page: 页码
            page_size: 每页数量
        """
        safe_page = max(1, int(page))
        safe_size = max(1, min(100, int(page_size)))
        async with self._uow_factory() as uow:
            items, total = await uow.credit.list_ledger(
                "user", user_id,
                limit=safe_size, offset=(safe_page - 1) * safe_size,
            )
        return {
            "items": [{
                "direction": item.direction.value,
                "amount": item.amount,
                "reason": item.reason,
                "plan_key": item.plan_key,
                "ref_type": item.ref_type,
                "ref_id": item.ref_id,
                "balance_after": item.balance_after,
                "created_at": iso_utc(item.created_at),
            } for item in items],
            "total": total,
            "page": safe_page,
            "page_size": safe_size,
        }

    async def list_user_plans(self) -> List[Dict[str, Any]]:
        """用户可升级的公开计划列表"""
        async with self._uow_factory() as uow:
            plans = await uow.subscription.list_plans()
        return [{
            "key": plan.key,
            "name": plan.name,
            "description": plan.description,
            "rank": plan.rank,
            "scope": plan.scope,
            "entitlements": dict(plan.entitlements),
        } for plan in plans if (
            plan.status == "active"
            and plan.is_public
            and plan.scope in ("personal", "both")
        )]

    # ==================== 用户自助：充值 / 升级 / 用量查询 ====================

    async def recharge_credits(
            self, user_id: str, amount: float,
            payment_channel: Optional[str] = None,
    ) -> Dict[str, Any]:
        """用户自助充值积分（内部入账，写入永久积分批次与流水）

        Args:
            user_id: 用户 ID
            amount: 充值积分数量（>0，保留两位小数）
            payment_channel: 支付渠道元信息（缺省 internal）

        Raises:
            BadRequestError: 充值数量非法或用户不存在
        """
        normalized = normalize_credit(amount)
        if normalized <= 0:
            raise BadRequestError(localized("Credit amount must be greater than 0"))
        channel = (payment_channel or "").strip()[:32] or "internal"
        source_ref = f"recharge:{uuid.uuid4().hex}"
        result = await self.grant(
            owner_type="user",
            owner_id=user_id,
            amount=normalized,
            reason="recharge",
            source=CreditSourceType.RECHARGE,
            source_ref=source_ref,
        )
        return {
            "grant_id": result["grant_id"],
            "amount": normalized,
            "balance_after": result["remaining"],
            "remaining": result["remaining"],
            "payment_channel": channel,
            "status": "completed",
        }

    async def upgrade_plan(self, user_id: str, plan_key: str) -> Dict[str, Any]:
        """用户自助升级个人套餐：切换订阅并按新周期发放套餐额度

        Args:
            user_id: 用户 ID
            plan_key: 目标计划标识

        Raises:
            NotFoundError: 用户不存在
            BadRequestError: 目标计划不可用、已是当前套餐或非更高档位
        """
        async with self._uow_factory() as uow:
            if not await uow.user.get_by_id(user_id):
                raise NotFoundError(localized("User [{user_id}] not found", user_id=user_id))
            plan = await self._grant_service.validate_subscription_plan(
                uow, plan_key, "user",
            )
            if not plan.is_public:
                raise BadRequestError(localized("The plan is not available for upgrade"))
            current_sub = await uow.subscription.get_active_subscription("user", user_id)
            if current_sub is not None:
                if current_sub.plan_key == plan_key:
                    raise BadRequestError(localized("You are already on this plan"))
                current_plan = await uow.subscription.get_plan(current_sub.plan_key)
                if current_plan is not None and plan.rank <= current_plan.rank:
                    raise BadRequestError(localized("The target plan is not an upgrade"))
            now = _utc_now_naive()
            period_days = int((plan.entitlements or {}).get("credits.period_days") or 30)
            if period_days <= 0:
                period_days = 30
            period_end = now + timedelta(days=period_days)
            subscription = Subscription(
                subject_type=SubscriptionSubjectType.USER,
                subject_id=user_id,
                plan_key=plan_key,
                status=SubscriptionStatus.ACTIVE,
                started_at=now,
                current_period_end=period_end,
                created_by=user_id,
            )
            await uow.subscription.save_subscription(subscription)
            await self._grant_service.replace_cycle_grant(
                uow, "user", user_id, subscription, plan, now=now,
            )
        return {
            "plan_key": plan.key,
            "plan_name": plan.name,
            "scope": plan.scope,
            "subscription_status": SubscriptionStatus.ACTIVE.value,
            "effective_at": iso_utc(now),
            "effective_until": iso_utc(period_end),
        }

    async def list_usage(
            self, user_id: str, page: int = 1, page_size: int = 20,
    ) -> Dict[str, Any]:
        """用户本人每轮 token 用量明细与汇总

        Args:
            user_id: 用户 ID
            page: 页码
            page_size: 每页数量
        """
        safe_page = max(1, int(page))
        safe_size = max(1, min(100, int(page_size)))
        async with self._uow_factory() as uow:
            items, total = await uow.credit.list_turn_usage(
                user_id=user_id,
                limit=safe_size,
                offset=(safe_page - 1) * safe_size,
            )
            summary = await uow.credit.summarize_turn_usage(user_id=user_id)
        return {
            "items": [self._turn_usage_item(item) for item in items],
            "total": total,
            "page": safe_page,
            "page_size": safe_size,
            "summary": summary.model_dump(),
        }

    async def admin_usage(
            self, owner_type: str, owner_id: str,
            page: int = 1, page_size: int = 20,
    ) -> Dict[str, Any]:
        """管理端按用户或组织维度查询每轮 token 用量与汇总

        Args:
            owner_type: 主体类型（user/org）
            owner_id: 主体 ID
            page: 页码
            page_size: 每页数量
        """
        if owner_type not in ("user", "org"):
            raise BadRequestError("Invalid credit owner type")
        safe_page = max(1, int(page))
        safe_size = max(1, min(100, int(page_size)))
        filters = (
            {"user_id": owner_id} if owner_type == "user" else {"org_id": owner_id}
        )
        async with self._uow_factory() as uow:
            items, total = await uow.credit.list_turn_usage(
                limit=safe_size,
                offset=(safe_page - 1) * safe_size,
                **filters,
            )
            summary = await uow.credit.summarize_turn_usage(**filters)
        return {
            "items": [self._turn_usage_item(item) for item in items],
            "total": total,
            "page": safe_page,
            "page_size": safe_size,
            "summary": summary.model_dump(),
        }

    @staticmethod
    def _turn_usage_item(record: TurnUsageRecord) -> Dict[str, Any]:
        """每轮明细领域模型转接口字典

        Args:
            record: 单轮明细记录
        """
        return {
            "id": record.id,
            "session_id": record.session_id,
            "org_id": record.org_id,
            "model_id": record.model_id,
            "model_name": record.model_name,
            "feature": record.feature,
            "request_count": record.request_count,
            "prompt_tokens": record.prompt_tokens,
            "cached_tokens": record.cached_tokens,
            "completion_tokens": record.completion_tokens,
            "total_tokens": record.total_tokens,
            "billable_tokens": record.billable_tokens,
            "credit_multiplier": record.credit_multiplier,
            "credits_consumed": record.credits_consumed,
            "overflow_tokens": record.overflow_tokens,
            "billing_detail": [
                detail.model_dump() for detail in record.billing_detail
            ],
            "created_at": iso_utc(record.created_at),
        }
