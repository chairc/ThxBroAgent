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

"""AccessAdminService 有效访问预览辅助。

从 get_effective_access 拆出的用户/组织加载、有效权限码合并与订阅权益解析，
仅用于只读预览展示，不参与接口鉴权，保持既有合并与过滤口径。
"""
import logging
from typing import List, Optional, Tuple

from app.application.errors.exceptions import NotFoundError
from app.core.i18n import localized
from app.domain.identity.models.permission import is_asset_permission_code
from app.domain.identity.models.user import User
from app.domain.identity.services.access_resolver import (
    SCOPE_ORGANIZATION,
    SUPER_ADMIN_ROLE,
    resolve_effective_permission_codes,
    resolve_platform_user_permission_codes,
    resolve_scoped_permission_codes,
)
from app.domain.subscription.models.plan import SubscriptionSubjectType
from app.domain.subscription.services.entitlement_resolver import resolve_effective_plan

logger = logging.getLogger(__name__)


class AccessEffectiveAccessMixin:
    """有效访问预览子步骤职责"""

    async def _load_effective_user(
            self, uow, user_id: str, org_id: Optional[str],
    ) -> User:
        """读取用户并校验目标组织存在（预览前置检查）"""
        user = await uow.user.get_by_id(user_id)
        if not user:
            raise NotFoundError(localized("User [{user_id}] not found", user_id=user_id))
        if org_id is not None and not await uow.organization.get_by_id(org_id):
            raise NotFoundError(localized("Organization [{org_id}] not found", org_id=org_id))
        return user

    @staticmethod
    def _build_preview_assignments(scoped, platform_user_codes: List[str]):
        """全量预览时过滤组织授予中超过平台 user 上限的 asset 码"""
        # 全量授予并集预览：平台级授予与平台角色保持既有预览口径；
        # 组织授予中的 asset 码按平台 user 角色上限过滤，避免历史失效授权显示为生效
        ceiling = set(platform_user_codes)
        preview_assignments = []
        for assignment in scoped:
            if assignment.org_id is None:
                preview_assignments.append(assignment)
                continue
            filtered_codes = [
                code for code in assignment.role.permission_codes
                if not is_asset_permission_code(code) or code in ceiling
            ]
            if filtered_codes == assignment.role.permission_codes:
                preview_assignments.append(assignment)
                continue
            preview_assignments.append(assignment.model_copy(update={
                "role": assignment.role.model_copy(update={
                    "permission_codes": filtered_codes,
                }),
            }))
        return preview_assignments

    async def _resolve_effective_codes(
            self, uow, user: User, org_id: Optional[str],
            assignments, scoped,
    ) -> List[str]:
        """按作用域合并平台角色与授予得到有效权限码"""
        all_codes = None
        if user.role.value == SUPER_ADMIN_ROLE:
            all_codes = [item.code for item in await uow.access_control.list_permissions()]
        platform_roles = await uow.access_control.list_platform_roles()
        platform_role = next(
            (role for role in platform_roles if role.key == user.role.value),
            None,
        )
        platform_role_codes = platform_role.permission_codes if platform_role else []
        platform_user_codes = resolve_platform_user_permission_codes(platform_roles)
        if org_id is not None:
            return resolve_scoped_permission_codes(
                platform_role=user.role.value,
                platform_role_codes=platform_role_codes,
                assignments=assignments,
                org_id=org_id,
                scope=SCOPE_ORGANIZATION,
                all_permission_codes=all_codes,
                platform_user_codes=platform_user_codes,
            )
        preview_assignments = self._build_preview_assignments(scoped, platform_user_codes)
        codes = resolve_effective_permission_codes(
            user.role.value, preview_assignments, all_codes,
        )
        if user.role.value != SUPER_ADMIN_ROLE and platform_role:
            # 平台角色自身勾选的权限也计入有效权限（超管恒为全部权限）
            codes = sorted(set(codes) | set(platform_role_codes))
        return codes

    async def _resolve_entitlement_preview(
            self, uow, user: User, org_id: Optional[str],
    ) -> Tuple[Optional[str], Optional[str], str, dict]:
        """解析用户/组织有效订阅计划并输出计划来源与展示名"""
        default_plan = await uow.subscription.get_default_plan()
        user_plan = None
        user_plan_key = (
            await uow.subscription.list_active_plan_keys(
                SubscriptionSubjectType.USER.value, [user.id],
            )
        ).get(user.id)
        if user_plan_key:
            user_plan = await uow.subscription.get_plan(user_plan_key)
        org_plan = None
        if org_id is not None:
            org_plan_key = (
                await uow.subscription.list_active_plan_keys(
                    SubscriptionSubjectType.ORG.value, [org_id],
                )
            ).get(org_id)
            if org_plan_key:
                org_plan = await uow.subscription.get_plan(org_plan_key)
        plan_key, source, values = resolve_effective_plan(
            default_plan, user_plan, org_plan,
        )
        if source == "user" and user_plan is not None:
            plan_name = user_plan.name
        elif source == "org" and org_plan is not None:
            plan_name = org_plan.name
        elif source == "default" and default_plan is not None:
            plan_name = default_plan.name
        else:
            plan_name = None
        return plan_key, plan_name, source, values
