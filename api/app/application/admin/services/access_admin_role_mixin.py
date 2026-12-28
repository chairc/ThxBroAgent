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

"""AccessAdminService 角色更新编排辅助。

从 update_role 拆出的平台/组织角色范围校验、字段与权限码更新、
持有者授权版本递增及更新后统计，保持原有异常顺序与 UoW 调用次序。
"""
import logging
from typing import List, Optional, Tuple

from app.application.admin.base import (
    ensure_permission_subset,
    ensure_platform_permission_subset,
    require_organization_access,
)
from app.application.errors.exceptions import (
    BadRequestError,
    ForbiddenError,
    NotFoundError,
)
from app.core.i18n import localized
from app.domain.identity.models.permission import is_asset_permission_code
from app.domain.identity.models.role import Role
from app.domain.identity.models.user import User, UserRole
from app.domain.identity.services.access_resolver import SUPER_ADMIN_ROLE

logger = logging.getLogger(__name__)


class AccessRoleUpdateMixin:
    """角色更新子步骤职责"""

    async def _get_role_or_raise(self, uow, role_id: str) -> Role:
        """按 ID 读取角色，不存在时抛出 NotFoundError"""
        role = await uow.access_control.get_role(role_id)
        if not role:
            raise NotFoundError(localized("Role [{role_id}] not found", role_id=role_id))
        return role

    def _validate_platform_role_update(
            self, role: Role, org_id: Optional[str], operator: Optional[User],
            permission_codes: Optional[List[str]],
    ) -> None:
        """平台角色更新校验：组织入口误用、超管只读与权限不可改"""
        if org_id is not None:
            raise NotFoundError(localized("Role [{role_id}] not found", role_id=role.id))
        if (
            operator is not None
            and operator.role is not UserRole.SUPER_ADMIN
            and role.key == SUPER_ADMIN_ROLE
        ):
            raise ForbiddenError(localized(
                "Only a super administrator can edit the super administrator role",
            ))
        if permission_codes is not None and role.key == SUPER_ADMIN_ROLE:
            raise BadRequestError(
                "Super administrator permissions always include every permission "
                "and cannot be modified",
            )

    async def _validate_organization_role_update(
            self, uow, role: Role, org_id: Optional[str], name: Optional[str],
            description: Optional[str], operator: Optional[User],
    ) -> None:
        """组织角色更新校验：组织端点约束、归属匹配、操作者权限与系统角色名称只读"""
        if (
            org_id is None
            and operator is not None
            and operator.role is not UserRole.SUPER_ADMIN
        ):
            raise ForbiddenError(localized(
                "Organization roles must be managed through the organization endpoint",
            ))
        if org_id is not None and role.org_id is not None and role.org_id != org_id:
            raise NotFoundError(localized("Role [{role_id}] not found", role_id=role.id))
        if operator is not None and org_id is not None:
            await require_organization_access(
                uow, operator, org_id, "org.role.manage",
            )
        elif operator is not None and role.org_id is not None:
            await require_organization_access(
                uow, operator, role.org_id, "org.role.manage",
            )
        if role.is_system:
            # 内置角色名称与描述固定；权限码可配置（owner/admin 亦适用），
            # 仍受平台码过滤与操作者权限子集限制
            if name is not None or description is not None:
                raise BadRequestError("System role names are read-only")

    def _apply_role_fields(
            self, role: Role, name: Optional[str], description: Optional[str],
    ) -> None:
        """写入角色名称与描述（名称需去空白且非空）"""
        if name is not None:
            normalized_name = name.strip()
            if not normalized_name:
                raise BadRequestError("A role name is required")
            role.name = normalized_name
        if description is not None:
            role.description = description.strip()

    async def _apply_role_permission_update(
            self, uow, role: Role, org_id: Optional[str],
            operator: Optional[User], permission_codes: Optional[List[str]],
    ) -> None:
        """校验并写入角色权限码（组织/平台范围过滤与操作者权限子集限制）"""
        if permission_codes is None:
            return
        role.permission_codes = await self._require_permission_codes(
            uow, permission_codes,
        )
        if role.scope == "organization":
            self._reject_organization_role_codes(role.permission_codes)
            await self._reject_disabled_organization_asset_codes(
                uow, role.permission_codes,
            )
            if operator is not None:
                scope_org_id = role.org_id or org_id
                if scope_org_id:
                    await ensure_permission_subset(
                        uow, operator, scope_org_id, role.permission_codes,
                    )
        else:
            self._reject_platform_role_codes(role.permission_codes)
            if operator is not None:
                await ensure_platform_permission_subset(
                    uow, operator, role.permission_codes,
                )

    async def _bump_role_holders(self, uow, role: Role) -> None:
        """权限码变更后递增角色持有者授权快照版本"""
        holder_ids = set(await uow.access_control.list_role_holder_ids(role.id))
        if role.scope == "platform" and role.key in {item.value for item in UserRole}:
            holder_ids.update(
                user.id for user in await uow.user.list_by_role(role.key)
            )
        await uow.user.bump_authz_version(sorted(holder_ids))

    async def _collect_role_update_stats(
            self, uow, role: Role,
    ) -> Tuple[int, Optional[set[str]]]:
        """统计更新后角色授予数及组织资产码展示白名单"""
        if role.scope == "platform":
            assignment_count = (
                len(await uow.user.list_by_role(role.key))
                if role.key in {item.value for item in UserRole}
                else await uow.access_control.count_role_assignments(role.id)
            )
            return assignment_count, None
        assignment_count = await uow.access_control.count_role_assignments(role.id)
        allowed_asset_codes = {
            code for code in await self._platform_user_permission_codes(uow)
            if is_asset_permission_code(code)
        }
        return assignment_count, allowed_asset_codes
