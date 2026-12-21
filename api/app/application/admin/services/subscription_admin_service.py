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

"""订阅计划子服务：计划读取/新增/更新、订阅分配与额度发放。

计划只承载权益，不产出权限码；权益解析见
`domain/subscription/services/entitlement_resolver.py`，额度链见
`domain/subscription/services/credit_chain.py`。
"""
from datetime import datetime, timezone
import logging
import uuid
from typing import Any, Dict, List, Optional

from app.application.admin.base import AdminSubService, iso_utc, parse_iso_datetime
from app.application.admin.models import (
    AdminCancelSubscriptionResult,
    AdminPlanItem,
    AdminSubscriptionItem,
    CreditGrantItem,
    CreditGrantListResponse,
    CreditGrantResult,
)
from app.application.admin.services.credit_service import CreditService
from app.application.admin.services.subscription_grant_service import (
    SubscriptionGrantService,
)
from app.application.errors.exceptions import BadRequestError, NotFoundError
from app.application.identity.authz_audit_service import record_authz_event
from app.core.i18n import localized
from app.domain.identity.models.user import User
from app.domain.subscription.models.credit import CreditGrantStatus, normalize_credit
from app.domain.subscription.models.plan import (
    Plan,
    Subscription,
    SubscriptionStatus,
    SubscriptionSubjectType,
)

logger = logging.getLogger(__name__)

_SCALAR_TYPES = (bool, int, float, str)
_PLAN_SCOPES = ("personal", "organization", "both")
_PLAN_STATUSES = ("active", "disabled")
_MODEL_TIERS = ("basic", "standard", "advanced", "premium")


def _utc_now_naive() -> datetime:
    """返回无时区 UTC 当前时间"""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class SubscriptionAdminService(AdminSubService):
    """订阅计划子服务"""

    def __init__(self, uow_factory, prompt_cache=None) -> None:
        super().__init__(uow_factory, prompt_cache)
        self._grant_service = SubscriptionGrantService(uow_factory)
        self._credit_service = CreditService(uow_factory, self._grant_service)

    async def list_plans(self) -> List[AdminPlanItem]:
        """查询全部计划（含权益，按 rank 升序）"""
        async with self._uow_factory() as uow:
            plans = await uow.subscription.list_plans()
        return [self._plan_item(plan) for plan in plans]

    async def create_plan(
            self,
            name: str,
            scope: str,
            description: str = "",
            rank: int = 0,
            is_public: bool = True,
            is_default: bool = False,
            entitlements: Optional[Dict[str, Any]] = None,
    ) -> AdminPlanItem:
        """新建计划（类别仅接受 personal / organization，标识由后端生成 UUID）

        Args:
            name: 计划名称
            scope: 计划类别
            description: 计划描述
            rank: 档位排序
            is_public: 是否对外可见
            is_default: 是否默认计划
            entitlements: 权益键值表
        """
        normalized_name = (name or "").strip()
        if not normalized_name:
            raise BadRequestError("A plan name is required")
        if scope not in ("personal", "organization"):
            raise BadRequestError("Plan scope must be personal or organization")
        if is_default:
            raise BadRequestError("The default plan cannot be created here")
        validated_entitlements = self._validate_entitlements(entitlements or {})
        plan = Plan(
            key=str(uuid.uuid4()),
            name=normalized_name,
            rank=int(rank),
            description=(description or "").strip(),
            is_default=False,
            is_public=bool(is_public),
            status="active",
            scope=scope,
            entitlements=validated_entitlements,
        )
        async with self._uow_factory() as uow:
            await uow.subscription.save_plan(plan)
        return self._plan_item(plan)

    async def update_plan(
        self, plan_key: str,
        name: Optional[str] = None,
        description: Optional[str] = None,
        rank: Optional[int] = None,
        is_public: Optional[bool] = None,
        entitlements: Optional[Dict[str, Any]] = None,
        scope: Optional[str] = None,
        status: Optional[str] = None,
    ) -> AdminPlanItem:
        """更新计划展示信息、排序、类别、状态与权益（权益全量覆盖）

        Args:
            plan_key: 计划标识
            name: 计划名称
            description: 计划描述
            rank: 档位排序
            is_public: 是否对外可见
            entitlements: 权益键值表（None 表示保持不变）
            scope: 计划类别
            status: 计划状态（active/disabled）
        """
        async with self._uow_factory() as uow:
            plan = await uow.subscription.get_plan(plan_key)
            if not plan:
                raise NotFoundError(localized("Plan [{plan_key}] not found", plan_key=plan_key))
            if name is not None:
                normalized_name = name.strip()
                if not normalized_name:
                    raise BadRequestError("A plan name is required")
                plan.name = normalized_name
            if description is not None:
                plan.description = description.strip()
            if rank is not None:
                plan.rank = int(rank)
            if is_public is not None:
                plan.is_public = is_public
            if scope is not None:
                if scope not in _PLAN_SCOPES:
                    raise BadRequestError("Invalid plan scope")
                await self._validate_scope_change(uow, plan, scope)
                plan.scope = scope
            if status is not None:
                if status not in _PLAN_STATUSES:
                    raise BadRequestError("Invalid plan status")
                if status == "disabled" and plan.is_default:
                    raise BadRequestError("The default plan cannot be disabled")
                plan.status = status
            if entitlements is not None:
                plan.entitlements = self._validate_entitlements(entitlements)
            await uow.subscription.save_plan(plan)
        return self._plan_item(plan)

    async def delete_plan(self, plan_key: str) -> None:
        """删除计划（默认计划或存在订阅记录的计划不可删除）

        Args:
            plan_key: 计划标识
        """
        async with self._uow_factory() as uow:
            plan = await uow.subscription.get_plan(plan_key)
            if not plan:
                raise NotFoundError(localized("Plan [{plan_key}] not found", plan_key=plan_key))
            if plan.is_default:
                raise BadRequestError(localized("The default plan cannot be deleted"))
            if await uow.subscription.count_plan_subscriptions(plan_key) > 0:
                raise BadRequestError(localized("Cannot delete a plan that has subscriptions"))
            await uow.subscription.delete_plan(plan_key)

    @staticmethod
    async def _validate_scope_change(uow, plan: Plan, new_scope: str) -> None:
        """校验计划类别切换不会与生效订阅冲突

        Args:
            uow: 工作单元
            plan: 计划
            new_scope: 新类别
        """
        if new_scope == "both" or new_scope == plan.scope:
            return
        subject_types = await uow.subscription.list_active_subject_types(plan.key)
        if new_scope == "personal" and "org" in subject_types:
            raise BadRequestError(localized(
                "Cannot change scope while active subscriptions exist",
            ))
        if new_scope == "organization" and "user" in subject_types:
            raise BadRequestError(localized(
                "Cannot change scope while active subscriptions exist",
            ))

    async def assign_user_subscription(
        self, user_id: str, plan_key: str,
        current_period_end: Optional[str] = None,
        operator_id: Optional[str] = None,
    ) -> AdminSubscriptionItem:
        """分配/变更用户订阅，并同步替换周期额度

        Args:
            user_id: 用户 ID
            plan_key: 计划标识
            current_period_end: 当前周期结束时间（ISO8601）
            operator_id: 操作者 ID
        """
        async with self._uow_factory() as uow:
            if not await uow.user.get_by_id(user_id):
                raise NotFoundError(localized("User [{user_id}] not found", user_id=user_id))
            plan = await self._grant_service.validate_subscription_plan(uow, plan_key, "user")
            subscription = Subscription(
                subject_type=SubscriptionSubjectType.USER,
                subject_id=user_id,
                plan_key=plan_key,
                started_at=_utc_now_naive(),
                current_period_end=parse_iso_datetime(current_period_end),
                created_by=operator_id,
            )
            await uow.subscription.save_subscription(subscription)
            await self._grant_service.replace_cycle_grant(
                uow, "user", user_id, subscription, plan,
            )
        return AdminSubscriptionItem(
            subject_type=subscription.subject_type.value,
            subject_id=subscription.subject_id,
            plan_key=subscription.plan_key,
            status=subscription.status.value,
            started_at=iso_utc(subscription.started_at),
            current_period_end=iso_utc(subscription.current_period_end),
        )

    async def cancel_user_subscription(
            self, user_id: str, operator: Optional[User] = None,
    ) -> AdminCancelSubscriptionResult:
        """取消用户生效套餐并同步清理周期额度与审计

        同一 UoW 事务内完成：订阅置为 canceled、有效期截止到当前时间、
        生效中的周期额度全部作废并写 period_expire 流水、追加审计事件。

        Args:
            user_id: 用户 ID
            operator: 操作者（写入审计事件）

        Raises:
            NotFoundError: 用户不存在
            BadRequestError: 用户当前没有生效订阅
        """
        async with self._uow_factory() as uow:
            user = await uow.user.get_by_id_for_update(user_id)
            if not user:
                raise NotFoundError(localized("User [{user_id}] not found", user_id=user_id))
            subscription = await uow.subscription.get_active_subscription(
                SubscriptionSubjectType.USER.value, user_id,
            )
            if subscription is None:
                raise BadRequestError(localized("The user has no active subscription"))
            plan = await uow.subscription.get_plan(subscription.plan_key)
            now = _utc_now_naive()
            previous_period_end = subscription.current_period_end
            subscription.status = SubscriptionStatus.CANCELED
            subscription.current_period_end = now
            await uow.subscription.save_subscription(subscription)
            expired_grants = await self._grant_service.expire_cycle_grants(
                uow, SubscriptionSubjectType.USER.value, user_id, now=now,
            )
            detail = {
                "plan_key": subscription.plan_key,
                "plan_name": plan.name if plan is not None else None,
                "previous_status": SubscriptionStatus.ACTIVE.value,
                "previous_period_end": iso_utc(previous_period_end),
                "result": SubscriptionStatus.CANCELED.value,
                "canceled_at": iso_utc(now),
                "expired_grants": expired_grants,
            }
            await record_authz_event(
                uow,
                action="subscription.cancel",
                target_type="user",
                operator=operator,
                target_id=user_id,
                target_user_id=user_id,
                detail=detail,
            )
        logger.info(
            "admin_audit action=cancel_user_subscription operator=%s target=%s "
            "plan_key=%s plan_name=%s expired_grants=%s result=canceled",
            operator.id if operator is not None else "system",
            user_id,
            detail["plan_key"],
            detail["plan_name"],
            expired_grants,
        )
        return AdminCancelSubscriptionResult(
            subject_type=SubscriptionSubjectType.USER.value,
            subject_id=user_id,
            plan_key=detail["plan_key"],
            plan_name=detail["plan_name"],
            status=SubscriptionStatus.CANCELED.value,
            canceled_at=detail["canceled_at"],
            expired_grants=expired_grants,
        )

    async def grant_credits(
            self,
            owner_type: str,
            owner_id: str,
            amount: float,
            reason: str = "",
            plan_key: Optional[str] = None,
            period_start: Optional[str] = None,
            period_end: Optional[str] = None,
            source_ref: Optional[str] = None,
    ) -> CreditGrantResult:
        """管理员发放额度

        Args:
            owner_type: 归属主体类型(user/org)
            owner_id: 归属主体 ID
            amount: 发放数量
            reason: 原因
            plan_key: 关联计划
            period_start: 开始时间
            period_end: 结束时间
            source_ref: 幂等引用
        """
        if owner_type not in ("user", "org"):
            raise BadRequestError("Invalid credit owner type")
        if plan_key:
            async with self._uow_factory() as uow:
                plan = await uow.subscription.get_plan(plan_key)
            if plan is not None:
                expected_scope = "organization" if owner_type == "org" else "personal"
                if plan.scope not in ("both", expected_scope):
                    raise BadRequestError(localized(
                        "Plan scope must match the subscription subject type",
                    ))
        result = await self._credit_service.grant(
            owner_type=owner_type,
            owner_id=owner_id,
            amount=normalize_credit(amount),
            reason=reason or "admin_grant",
            plan_key=plan_key,
            period_start=parse_iso_datetime(period_start),
            period_end=parse_iso_datetime(period_end),
            source_ref=source_ref,
        )
        return CreditGrantResult(
            grant_id=result.get("grant_id"),
            granted=result.get("granted", 0),
            remaining=result.get("remaining", 0),
            balance_after=result.get("remaining", 0),
            period_start=result.get("period_start"),
            period_end=result.get("period_end"),
        )

    async def adjust_credits(
            self,
            owner_type: str,
            owner_id: str,
            amount: float,
            reason: str = "",
            source_ref: Optional[str] = None,
    ) -> CreditGrantResult:
        """管理员调整额度（正数发放，负数回收）

        Args:
            owner_type: 归属主体类型
            owner_id: 归属主体 ID
            amount: 调整数量
            reason: 原因
            source_ref: 幂等引用
        """
        result = await self._credit_service.adjust(
            owner_type=owner_type,
            owner_id=owner_id,
            amount=normalize_credit(amount),
            reason=reason,
            source_ref=source_ref,
        )
        return CreditGrantResult(
            adjusted=result.get("adjusted", 0),
            balance_after=result.get("balance_after", 0),
            remaining=result.get("balance_after", 0),
        )

    async def list_credits(
            self, plan_key: str, owner_type: str, owner_id: str,
    ) -> CreditGrantListResponse:
        """查询某主体在指定计划下的额度授予

        Args:
            plan_key: 计划标识
            owner_type: 归属主体类型
            owner_id: 归属主体 ID
        """
        async with self._uow_factory() as uow:
            grants = await uow.credit.list_grants(owner_type, owner_id)
        matched = [grant for grant in grants if grant.plan_key == plan_key]
        items = [CreditGrantItem(
            grant_id=grant.id,
            owner_type=grant.owner_type,
            owner_id=grant.owner_id,
            source=grant.source.value,
            plan_key=grant.plan_key,
            amount=grant.amount,
            consumed=grant.consumed,
            remaining=grant.remaining,
            status=grant.status.value,
            period_start=iso_utc(grant.period_start),
            period_end=iso_utc(grant.period_end),
        ) for grant in matched]
        return CreditGrantListResponse(
            grants=items,
            total_granted=normalize_credit(sum(item.amount for item in items)),
            total_consumed=normalize_credit(sum(item.consumed for item in items)),
            total_remaining=normalize_credit(sum(
                item.remaining for item in items if item.status == CreditGrantStatus.ACTIVE.value
            )),
        )

    async def get_credit_pricing(self) -> Dict[str, Any]:
        """读取积分定价配置"""
        return await self._credit_service.get_pricing()

    async def get_credit_usage(
            self, owner_type: str, owner_id: str,
            page: int = 1, page_size: int = 20,
    ) -> Dict[str, Any]:
        """按用户或组织维度查询每轮 token 用量与汇总

        Args:
            owner_type: 主体类型（user/org）
            owner_id: 主体 ID
            page: 页码
            page_size: 每页数量
        """
        return await self._credit_service.admin_usage(
            owner_type, owner_id, page=page, page_size=page_size,
        )

    async def update_credit_pricing(
            self, raw: Dict[str, Any], operator_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """保存积分定价配置

        Args:
            raw: 定价配置
            operator_id: 操作者 ID
        """
        return await self._credit_service.update_pricing(raw, operator_id=operator_id)

    @staticmethod
    def _plan_item(plan: Plan) -> AdminPlanItem:
        """计划领域模型转管理端 DTO"""
        return AdminPlanItem(
            key=plan.key,
            name=plan.name,
            rank=plan.rank,
            description=plan.description,
            is_default=plan.is_default,
            is_public=plan.is_public,
            status=plan.status,
            scope=plan.scope,
            entitlements=dict(plan.entitlements),
        )

    @staticmethod
    def _validate_entitlements(entitlements: Dict[str, Any]) -> Dict[str, Any]:
        """校验权益值类型为标量（并校验 models.tier 枚举）

        Args:
            entitlements: 权益键值表
        """
        for key, value in entitlements.items():
            if not str(key).strip():
                raise BadRequestError("Entitlement keys must not be empty")
            if not isinstance(value, _SCALAR_TYPES):
                raise BadRequestError(
                    localized(
                        "Entitlement [{key}] must be a boolean, number or string",
                        key=key,
                    ),
                )
        tier = entitlements.get("models.tier")
        if tier is not None and tier not in _MODEL_TIERS:
            raise BadRequestError(localized("The model tier is invalid"))
        return dict(entitlements)
