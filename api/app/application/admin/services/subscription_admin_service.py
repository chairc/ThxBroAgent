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

"""订阅计划子服务：计划读取/更新与用户订阅分配。

计划只承载权益，不产出权限码；权益解析见
`domain/subscription/services/entitlement_resolver.py`。
"""
from typing import Any, Dict, List, Optional

from app.application.admin.base import AdminSubService, iso_utc, parse_iso_datetime
from app.application.admin.models import AdminPlanItem, AdminSubscriptionItem
from app.application.errors.exceptions import BadRequestError, NotFoundError
from app.core.i18n import localized
from app.domain.subscription.models.plan import Plan, Subscription, SubscriptionSubjectType

_SCALAR_TYPES = (bool, int, float, str)


class SubscriptionAdminService(AdminSubService):
    """订阅计划子服务"""

    async def list_plans(self) -> List[AdminPlanItem]:
        """查询全部计划（含权益，按 rank 升序）"""
        async with self._uow_factory() as uow:
            plans = await uow.subscription.list_plans()
        return [self._plan_item(plan) for plan in plans]

    async def update_plan(
        self, plan_key: str,
        name: Optional[str] = None,
        description: Optional[str] = None,
        is_public: Optional[bool] = None,
        entitlements: Optional[Dict[str, Any]] = None,
    ) -> AdminPlanItem:
        """更新计划展示信息与权益（权益全量覆盖）

        Args:
            plan_key: 计划标识
            name: 计划名称
            description: 计划描述
            is_public: 是否对外可见
            entitlements: 权益键值表（None 表示保持不变）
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
            if is_public is not None:
                plan.is_public = is_public
            if entitlements is not None:
                plan.entitlements = self._validate_entitlements(entitlements)
            await uow.subscription.save_plan(plan)
        return self._plan_item(plan)

    async def assign_user_subscription(
        self, user_id: str, plan_key: str,
        current_period_end: Optional[str] = None,
        operator_id: Optional[str] = None,
    ) -> AdminSubscriptionItem:
        """分配/变更用户订阅

        Args:
            user_id: 用户 ID
            plan_key: 计划标识
            current_period_end: 当前周期结束时间（ISO8601）
            operator_id: 操作者 ID
        """
        async with self._uow_factory() as uow:
            if not await uow.user.get_by_id(user_id):
                raise NotFoundError(localized("User [{user_id}] not found", user_id=user_id))
            if not await uow.subscription.get_plan(plan_key):
                raise BadRequestError(localized("Plan [{plan_key}] not found", plan_key=plan_key))
            subscription = Subscription(
                subject_type=SubscriptionSubjectType.USER,
                subject_id=user_id,
                plan_key=plan_key,
                current_period_end=parse_iso_datetime(current_period_end),
                created_by=operator_id,
            )
            await uow.subscription.save_subscription(subscription)
        return AdminSubscriptionItem(
            subject_type=subscription.subject_type.value,
            subject_id=subscription.subject_id,
            plan_key=subscription.plan_key,
            status=subscription.status.value,
            started_at=iso_utc(subscription.started_at),
            current_period_end=iso_utc(subscription.current_period_end),
        )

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
            entitlements=dict(plan.entitlements),
        )

    @staticmethod
    def _validate_entitlements(entitlements: Dict[str, Any]) -> Dict[str, Any]:
        """校验权益值类型为标量

        Args:
            entitlements: 权益键值表
        """
        for key, value in entitlements.items():
            if not key.strip():
                raise BadRequestError("Entitlement keys must not be empty")
            if not isinstance(value, _SCALAR_TYPES):
                raise BadRequestError(
                    localized(
                        "Entitlement [{key}] must be a boolean, number or string",
                        key=key,
                    ),
                )
        return dict(entitlements)
