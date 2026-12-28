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
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Callable, Dict, List, Optional

from app.application.admin.base import iso_utc
from app.application.admin.services.credit_billing_mixin import (
    CreditBillingMixin,
    _CREDIT_PRICING_KEY,
    _utc_now_naive,
)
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
from app.domain.ports.storage.uow import IUnitOfWork
from app.domain.subscription.models.credit import (
    CreditDirection,
    CreditGrant,
    CreditGrantStatus,
    CreditLedgerEntry,
    CreditSourceType,
    TurnUsageRecord,
    normalize_credit,
)
from app.domain.subscription.models.plan import (
    Subscription,
    SubscriptionStatus,
    SubscriptionSubjectType,
)
from app.domain.subscription.services.credit_chain import (
    INTEGRAL_SOURCES,
    is_grant_active,
    sort_grants_for_consumption,
)
from app.domain.subscription.services.credit_pricing import (
    resolve_cached_token_weight,
    validate_pricing,
)
from app.domain.subscription.services.plan_exemption import is_plan_exempt_user

logger = logging.getLogger(__name__)





@dataclass


@dataclass


class CreditService(CreditBillingMixin):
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




    # ==================== 链解析 ====================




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
            model_mult = self._pick_model_multiplier(model_multiplier, config_mult)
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
            context, org_id = await self._resolve_consume_scope(
                uow, user, user_id, credits_on, exempt,
            )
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
            if exempt or not credits_on or billable <= 0 or model_mult <= 0:
                if usage_on:
                    await uow.credit.save_turn_usage(record)
                return 0.0
            total_consumed, details, tokens_left = await self._consume_chain_segments(
                uow, context, user_id, session_id, billable, model_mult, feature_mult, now,
            )
            record.billing_detail = details
            record.credits_consumed = total_consumed
            if tokens_left > 1e-9:
                record.overflow_tokens = round(tokens_left, 4)
                await self._record_credit_overflow(uow, user_id, session_id, tokens_left, now)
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
