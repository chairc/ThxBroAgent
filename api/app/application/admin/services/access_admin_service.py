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

"""角色与权限子服务：角色 CRUD、权限目录、角色授予与有效访问预览。

有效访问只用于展示"该用户在该组织里能做什么"，不参与任何接口鉴权。
"""
import re
from typing import List, Optional

from app.application.admin.base import (
    AdminSubService,
    ensure_permission_subset,
    ensure_platform_permission_subset,
    require_organization_access,
)
from app.application.admin.models import (
    AdminEffectiveAccessResponse,
    AdminEffectiveEntitlements,
    AdminEffectiveRoleItem,
    AdminPermissionItem,
    AdminPermissionListResponse,
    AdminRoleItem,
)
from app.application.errors.exceptions import (
    BadRequestError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
)
from app.application.identity.authz_audit_service import record_authz_event
from app.core.i18n import localized
from app.domain.identity.models.permission import (
    Permission,
    is_asset_permission_code,
    is_organization_configurable_code,
    is_platform_role_configurable_code,
    resolve_permission_surface,
)
from app.domain.identity.models.role import Role
from app.domain.identity.models.user import User, UserRole
from app.domain.identity.services.access_resolver import (
    SCOPE_ORGANIZATION,
    SUPER_ADMIN_ROLE,
    resolve_effective_permission_codes,
    resolve_platform_user_permission_codes,
    resolve_scoped_permission_codes,
)
from app.domain.subscription.models.plan import SubscriptionSubjectType
from app.domain.subscription.services.entitlement_resolver import resolve_effective_plan
from app.domain.subscription.services.plan_exemption import is_plan_exempt_role

_ROLE_KEY_PATTERN = re.compile(r"^[a-z][a-z0-9-]{1,63}$")


class AccessAdminService(AdminSubService):
    """角色与权限子服务"""

    async def list_permissions(self) -> AdminPermissionListResponse:
        """查询权限码目录（按分类分组）"""
        async with self._uow_factory() as uow:
            permissions = await uow.access_control.list_permissions()
        return self._permission_list_response(permissions)

    async def list_organization_role_permissions(self) -> AdminPermissionListResponse:
        """查询组织角色可配置权限目录（平台作用域）

        仅返回组织角色可配置码（org.* / page.organization.* / 平台内置 user 角色
        已勾选的 asset.*），供平台角色管理查看组织角色权限；接口按
        `admin.permissions.org.read` 判定，不要求调用者属于目标组织。
        """
        async with self._uow_factory() as uow:
            permissions = await uow.access_control.list_permissions()
            platform_user_codes = await self._platform_user_permission_codes(uow)
        return self._permission_list_response(
            self._filter_organization_catalog(permissions, platform_user_codes),
        )

    async def list_organization_permissions(
        self, org_id: str, operator: User,
    ) -> AdminPermissionListResponse:
        """组织作用域权限目录（成员可读，仅组织面与业务能力）

        Args:
            org_id: 组织 ID
            operator: 操作者
        """
        async with self._uow_factory() as uow:
            await require_organization_access(uow, operator, org_id, "org.read")
            permissions = await uow.access_control.list_permissions()
            platform_user_codes = await self._platform_user_permission_codes(uow)
        return self._permission_list_response(
            self._filter_organization_catalog(permissions, platform_user_codes),
        )

    async def list_roles(
        self, org_id: Optional[str] = None, scope: str = "organization",
        operator: Optional[User] = None,
    ) -> List[AdminRoleItem]:
        """查询角色

        Args:
            org_id: 组织 ID（scope=organization 且为空时返回系统模板）
            scope: 作用域（organization=组织角色与模板；platform=平台身份角色）
            operator: 操作者；组织作用域下校验成员与 org.read
        """
        if scope == "platform":
            async with self._uow_factory() as uow:
                roles = await uow.access_control.list_platform_roles()
                counts = {
                    role.id: len(await uow.user.list_by_role(role.key))
                    for role in roles
                    if role.key in {item.value for item in UserRole}
                }
            return [self._role_item(role, counts.get(role.id, 0)) for role in roles]

        async with self._uow_factory() as uow:
            if operator is not None and org_id is not None:
                await require_organization_access(uow, operator, org_id, "org.read")
            if org_id is not None and not await uow.organization.get_by_id(org_id):
                raise NotFoundError(localized("Organization [{org_id}] not found", org_id=org_id))
            roles = await uow.access_control.list_roles(org_id)
            counts = {
                role.id: await uow.access_control.count_role_assignments(role.id)
                for role in roles
            }
            allowed_asset_codes = {
                code for code in await self._platform_user_permission_codes(uow)
                if is_asset_permission_code(code)
            }
        return [
            self._role_item(
                role, counts.get(role.id, 0),
                allowed_asset_codes=allowed_asset_codes,
            )
            for role in roles
        ]

    async def create_role(
        self, org_id: Optional[str], key: str, name: str,
        description: str = "", permission_codes: Optional[List[str]] = None,
        operator: Optional[User] = None,
    ) -> AdminRoleItem:
        """新建角色（平台或组织自定义角色）

        Args:
            org_id: 组织 ID；为空表示平台级角色
            key: 角色标识
            name: 角色名称
            description: 角色描述
            permission_codes: 权限码列表
            operator: 操作者
        """
        normalized_key = key.strip().lower()
        normalized_name = name.strip()
        if not _ROLE_KEY_PATTERN.match(normalized_key):
            raise BadRequestError(
                "Role key must be 2-64 characters of lowercase letters, digits or hyphens",
            )
        if not normalized_name:
            raise BadRequestError("A role name is required")

        async with self._uow_factory() as uow:
            if org_id is None:
                existing = await uow.access_control.list_platform_roles()
                if any(role.key == normalized_key for role in existing):
                    raise ConflictError(localized("Role [{key}] already exists", key=normalized_key))
                codes = await self._require_permission_codes(uow, permission_codes or [])
                self._reject_platform_role_codes(codes)
                if operator is not None:
                    await ensure_platform_permission_subset(uow, operator, codes)
                role = Role(
                    key=normalized_key,
                    name=normalized_name,
                    description=description.strip(),
                    is_system=False,
                    scope="platform",
                    permission_codes=codes,
                )
                await uow.access_control.save_role(role)
                await record_authz_event(
                    uow,
                    action="role.create",
                    target_type="role",
                    operator=operator,
                    target_id=role.id,
                    detail={"key": role.key, "scope": "platform", "permission_codes": len(role.permission_codes)},
                )
                return self._role_item(role, 0)

            if operator is not None:
                if operator.role is UserRole.ADMIN:
                    raise ForbiddenError(localized("You do not have permission to manage this organization"))
                await require_organization_access(uow, operator, org_id, "org.role.manage")
            if not await uow.organization.get_by_id(org_id):
                raise NotFoundError(localized("Organization [{org_id}] not found", org_id=org_id))
            existing = await uow.access_control.list_roles(org_id, include_system=False)
            if any(role.key == normalized_key for role in existing):
                raise ConflictError(localized("Role [{key}] already exists in this organization", key=normalized_key))
            codes = await self._require_permission_codes(uow, permission_codes or [])
            self._reject_organization_role_codes(codes)
            await self._reject_disabled_organization_asset_codes(uow, codes)
            if operator is not None:
                await ensure_permission_subset(uow, operator, org_id, codes)

            role = Role(
                org_id=org_id,
                key=normalized_key,
                name=normalized_name,
                description=description.strip(),
                is_system=False,
                permission_codes=codes,
            )
            await uow.access_control.save_role(role)
            await record_authz_event(
                uow,
                action="role.create",
                target_type="role",
                operator=operator,
                org_id=org_id,
                target_id=role.id,
                detail={"key": role.key, "permission_codes": len(role.permission_codes)},
            )
            allowed_asset_codes = {
                code for code in await self._platform_user_permission_codes(uow)
                if is_asset_permission_code(code)
            }
        return self._role_item(role, 0, allowed_asset_codes=allowed_asset_codes)

    async def update_role(
        self, role_id: str,
        name: Optional[str] = None,
        description: Optional[str] = None,
        permission_codes: Optional[List[str]] = None,
        org_id: Optional[str] = None,
        operator: Optional[User] = None,
    ) -> AdminRoleItem:
        """更新角色

        Args:
            role_id: 角色 ID
            name: 角色名称
            description: 角色描述
            permission_codes: 权限码列表（None 表示保持不变）
            org_id: 目标组织 ID；传入时校验角色归属
            operator: 操作者
        """
        async with self._uow_factory() as uow:
            role = await uow.access_control.get_role(role_id)
            if not role:
                raise NotFoundError(localized("Role [{role_id}] not found", role_id=role_id))
            if role.scope == "platform":
                if org_id is not None:
                    raise NotFoundError(localized("Role [{role_id}] not found", role_id=role_id))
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
            else:
                if (
                    org_id is None
                    and operator is not None
                    and operator.role is not UserRole.SUPER_ADMIN
                ):
                    raise ForbiddenError(localized(
                        "Organization roles must be managed through the organization endpoint",
                    ))
                if org_id is not None and role.org_id is not None and role.org_id != org_id:
                    raise NotFoundError(localized("Role [{role_id}] not found", role_id=role_id))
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
            if name is not None:
                normalized_name = name.strip()
                if not normalized_name:
                    raise BadRequestError("A role name is required")
                role.name = normalized_name
            if description is not None:
                role.description = description.strip()
            if permission_codes is not None:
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
            await uow.access_control.save_role(role)
            if permission_codes is not None:
                holder_ids = set(await uow.access_control.list_role_holder_ids(role.id))
                if role.scope == "platform" and role.key in {item.value for item in UserRole}:
                    holder_ids.update(
                        user.id for user in await uow.user.list_by_role(role.key)
                    )
                await uow.user.bump_authz_version(sorted(holder_ids))
            await record_authz_event(
                uow,
                action="role.update",
                target_type="role",
                operator=operator,
                org_id=role.org_id,
                target_id=role.id,
                detail={
                    "key": role.key,
                    "permission_codes": len(role.permission_codes),
                },
            )
            if role.scope == "platform":
                assignment_count = (
                    len(await uow.user.list_by_role(role.key))
                    if role.key in {item.value for item in UserRole}
                    else await uow.access_control.count_role_assignments(role.id)
                )
                allowed_asset_codes = None
            else:
                assignment_count = await uow.access_control.count_role_assignments(role.id)
                allowed_asset_codes = {
                    code for code in await self._platform_user_permission_codes(uow)
                    if is_asset_permission_code(code)
                }
        return self._role_item(role, assignment_count, allowed_asset_codes=allowed_asset_codes)

    async def delete_role(
        self, role_id: str, org_id: Optional[str] = None,
        operator: Optional[User] = None,
    ) -> None:
        """删除自定义角色（系统角色与仍被授予的角色不可删）

        Args:
            role_id: 角色 ID
            org_id: 目标组织 ID；传入时校验角色归属
            operator: 操作者
        """
        async with self._uow_factory() as uow:
            role = await uow.access_control.get_role(role_id)
            if not role:
                raise NotFoundError(localized("Role [{role_id}] not found", role_id=role_id))
            if role.scope == "platform":
                if org_id is not None:
                    raise NotFoundError(localized("Role [{role_id}] not found", role_id=role_id))
                if role.is_system:
                    raise BadRequestError("System roles cannot be deleted")
            else:
                if (
                    org_id is None
                    and operator is not None
                    and operator.role is not UserRole.SUPER_ADMIN
                ):
                    raise ForbiddenError(localized(
                        "Organization roles must be managed through the organization endpoint",
                    ))
                if org_id is not None and role.org_id is not None and role.org_id != org_id:
                    raise NotFoundError(localized("Role [{role_id}] not found", role_id=role_id))
                if role.is_system:
                    raise BadRequestError("System roles cannot be deleted")
                if operator is not None and org_id is not None:
                    await require_organization_access(
                        uow, operator, org_id, "org.role.manage",
                    )
                elif operator is not None and role.org_id is not None:
                    await require_organization_access(
                        uow, operator, role.org_id, "org.role.manage",
                    )
            if await uow.access_control.count_role_assignments(role_id) > 0:
                raise ConflictError(
                    "The role is still assigned to users; revoke it before deleting",
                )
            await uow.access_control.delete_role(role_id)
            await record_authz_event(
                uow,
                action="role.delete",
                target_type="role",
                operator=operator,
                org_id=role.org_id,
                target_id=role_id,
                detail={"key": role.key},
            )

    async def set_user_roles(
        self, user_id: str, org_id: Optional[str],
        role_ids: List[str], operator_id: Optional[str] = None,
        operator: Optional[User] = None,
    ) -> AdminEffectiveAccessResponse:
        """全量覆盖用户在指定作用域内的角色授予

        Args:
            user_id: 用户 ID
            org_id: 组织 ID（空 = 平台级）
            role_ids: 角色 ID 列表
            operator_id: 操作者 ID
            operator: 操作者；传入时校验作用域权限与防提权
        """
        async with self._uow_factory() as uow:
            if not await uow.user.get_by_id(user_id):
                raise NotFoundError(localized("User [{user_id}] not found", user_id=user_id))
            if org_id is None:
                if operator is not None and operator.role is not UserRole.SUPER_ADMIN:
                    raise ForbiddenError(localized("Only a super administrator can assign platform roles"))
                roles = await self._require_roles(uow, None, role_ids)
                if any(role.is_system for role in roles):
                    raise BadRequestError(
                        "Built-in platform roles are bound to user types and cannot be granted",
                    )
            else:
                if operator is not None:
                    await require_organization_access(
                        uow, operator, org_id, "org.user.write",
                    )
                if not await uow.organization.get_by_id(org_id):
                    raise NotFoundError(localized("Organization [{org_id}] not found", org_id=org_id))
                if not await uow.organization.get_member(org_id, user_id):
                    raise BadRequestError(
                        "The user must join the organization before roles can be granted",
                    )
                roles = await self._require_roles(uow, org_id, role_ids)
                if operator is not None and any(role.key == "owner" for role in roles):
                    raise BadRequestError(
                        "The owner role can only be assigned by transferring ownership",
                    )
                if operator is not None:
                    await ensure_permission_subset(
                        uow, operator, org_id,
                        {code for role in roles for code in role.permission_codes},
                    )
            await uow.access_control.set_user_roles(
                user_id, org_id, [role.id for role in roles], operator_id,
            )
            await uow.user.bump_authz_version([user_id])
            await record_authz_event(
                uow,
                action="grant.update",
                target_type="user",
                operator=operator,
                org_id=org_id,
                target_id=user_id,
                target_user_id=user_id,
                detail={"role_ids": [role.id for role in roles]},
            )
        return await self.get_effective_access(user_id, org_id)

    async def get_effective_access(
        self, user_id: str, org_id: Optional[str] = None,
    ) -> AdminEffectiveAccessResponse:
        """计算用户的有效权限与有效权益（只读预览）

        Args:
            user_id: 用户 ID
            org_id: 预览作用域组织 ID（空 = 全量授予并集）
        """
        async with self._uow_factory() as uow:
            user = await uow.user.get_by_id(user_id)
            if not user:
                raise NotFoundError(localized("User [{user_id}] not found", user_id=user_id))
            if org_id is not None and not await uow.organization.get_by_id(org_id):
                raise NotFoundError(localized("Organization [{org_id}] not found", org_id=org_id))

            assignments = await uow.access_control.list_user_assignments(user_id)
            scoped = [
                assignment for assignment in assignments
                if org_id is None or assignment.org_id in (None, org_id)
            ]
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
                codes = resolve_scoped_permission_codes(
                    platform_role=user.role.value,
                    platform_role_codes=platform_role_codes,
                    assignments=assignments,
                    org_id=org_id,
                    scope=SCOPE_ORGANIZATION,
                    all_permission_codes=all_codes,
                    platform_user_codes=platform_user_codes,
                )
            else:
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
                codes = resolve_effective_permission_codes(
                    user.role.value, preview_assignments, all_codes,
                )
                if user.role.value != SUPER_ADMIN_ROLE and platform_role:
                    # 平台角色自身勾选的权限也计入有效权限（超管恒为全部权限）
                    codes = sorted(set(codes) | set(platform_role_codes))

            default_plan = await uow.subscription.get_default_plan()
            user_plan = None
            user_plan_key = (
                await uow.subscription.list_active_plan_keys(
                    SubscriptionSubjectType.USER.value, [user_id],
                )
            ).get(user_id)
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

        return AdminEffectiveAccessResponse(
            user_id=user.id,
            username=user.username,
            platform_role=user.role.value,
            org_id=org_id,
            roles=[
                AdminEffectiveRoleItem(
                    role_id=assignment.role.id,
                    key=assignment.role.key,
                    name=assignment.role.name,
                    org_id=assignment.org_id,
                )
                for assignment in scoped
            ],
            permissions=codes,
            entitlements=AdminEffectiveEntitlements(
                plan_key=plan_key,
                plan_name=plan_name,
                source=source,
                values=values,
                exempt=is_plan_exempt_role(user.role.value),
            ),
        )

    # ==================== 内部工具方法 ====================

    @staticmethod
    def _permission_list_response(
            permissions: List[Permission],
    ) -> AdminPermissionListResponse:
        """把权限领域模型组装为管理端权限目录响应

        Args:
            permissions: 权限领域模型列表
        """
        items = [
            AdminPermissionItem(
                code=permission.code,
                resource=permission.resource,
                action=permission.action,
                category=permission.category,
                surface=resolve_permission_surface(permission.code),
                name=permission.name,
                description=permission.description,
                is_builtin=permission.is_builtin,
            )
            for permission in permissions
        ]
        categories: dict[str, List[AdminPermissionItem]] = {}
        for item in items:
            categories.setdefault(item.category, []).append(item)
        return AdminPermissionListResponse(permissions=items, categories=categories)

    @staticmethod
    async def _platform_user_permission_codes(uow) -> List[str]:
        """读取平台内置 user 角色权限码

        Args:
            uow: 工作单元
        """
        platform_roles = await uow.access_control.list_platform_roles()
        return resolve_platform_user_permission_codes(platform_roles)

    @staticmethod
    def _filter_organization_catalog(
        permissions: List[Permission], platform_user_codes: List[str],
    ) -> List[Permission]:
        """按平台内置 user 角色的 asset 码过滤组织可配置权限目录

        Args:
            permissions: 全量权限目录
            platform_user_codes: 平台内置 user 角色权限码
        """
        enabled_assets = {
            code for code in platform_user_codes
            if is_asset_permission_code(code)
        }
        return [
            permission for permission in permissions
            if is_organization_configurable_code(permission.code)
            and (
                not is_asset_permission_code(permission.code)
                or permission.code in enabled_assets
            )
        ]

    @classmethod
    async def _reject_disabled_organization_asset_codes(
        cls, uow, codes: List[str],
    ) -> None:
        """拒绝组织角色持有平台内置 user 角色未勾选的 asset 码

        Args:
            uow: 工作单元
            codes: 组织角色权限码

        Raises:
            BadRequestError: 存在平台未启用的 asset 码
        """
        asset_codes = [code for code in codes if is_asset_permission_code(code)]
        if not asset_codes:
            return
        enabled = set(await cls._platform_user_permission_codes(uow))
        blocked = [code for code in asset_codes if code not in enabled]
        if blocked:
            raise BadRequestError(
                localized(
                    "Permission code [{code}] is not enabled for the platform user role",
                    code=blocked[0],
                ),
            )

    @staticmethod
    def _role_item(
        role: Role,
        assignment_count: int,
        allowed_asset_codes: Optional[set[str]] = None,
    ) -> AdminRoleItem:
        """角色领域模型转管理端列表项

        Args:
            role: 角色领域模型
            assignment_count: 授予次数
            allowed_asset_codes: 平台内置 user 角色启用的 asset 码集合；
                提供时滤除组织角色中已失效的 asset 码
        """
        permission_codes = list(role.permission_codes)
        if role.scope == "organization" and allowed_asset_codes is not None:
            permission_codes = [
                code for code in permission_codes
                if not is_asset_permission_code(code) or code in allowed_asset_codes
            ]
        return AdminRoleItem(
            role_id=role.id,
            org_id=role.org_id,
            key=role.key,
            name=role.name,
            description=role.description,
            is_system=role.is_system,
            scope=role.scope,
            permission_codes=permission_codes,
            assignment_count=assignment_count,
        )

    @staticmethod
    def _reject_organization_role_codes(codes: List[str]) -> None:
        """拒绝组织角色不可用的权限码

        Args:
            codes: 组织角色权限码

        Raises:
            BadRequestError: 存在不在 org.* / page.organization.* / asset.* 范围内的码
        """
        blocked = [code for code in codes if not is_organization_configurable_code(code)]
        if blocked:
            raise BadRequestError(
                localized(
                    "Permission code [{code}] is not available for organization roles",
                    code=blocked[0],
                ),
            )

    @staticmethod
    def _reject_platform_role_codes(codes: List[str]) -> None:
        """拒绝平台角色不可用的权限码

        Args:
            codes: 平台角色权限码

        Raises:
            BadRequestError: 存在不在 admin.* / page.admin.* / asset.* 范围内的码
        """
        blocked = [code for code in codes if not is_platform_role_configurable_code(code)]
        if blocked:
            raise BadRequestError(
                localized(
                    "Permission code [{code}] is not available for platform roles",
                    code=blocked[0],
                ),
            )

    @staticmethod
    async def _require_permission_codes(uow, codes: List[str]) -> List[str]:
        """校验权限码存在并去重排序

        Args:
            uow: 工作单元
            codes: 权限码列表
        """
        if not codes:
            return []
        available = {item.code for item in await uow.access_control.list_permissions()}
        missing = [code for code in codes if code not in available]
        if missing:
            raise BadRequestError(
                localized("Unknown permission code [{code}]", code=missing[0]),
            )
        return sorted(set(codes))

    @staticmethod
    async def _require_roles(uow, org_id: Optional[str], role_ids: List[str]) -> List[Role]:
        """校验角色存在且可用于该作用域

        Args:
            uow: 工作单元
            org_id: 组织 ID（空 = 平台级）
            role_ids: 角色 ID 列表
        """
        if not role_ids:
            return []
        if org_id is None:
            available = await uow.access_control.list_platform_roles()
        else:
            available = await uow.access_control.list_roles(org_id)
        by_id = {role.id: role for role in available}
        missing = [role_id for role_id in role_ids if role_id not in by_id]
        if missing:
            raise BadRequestError(
                localized("Role [{role_id}] is not available in this scope", role_id=missing[0]),
            )
        return [by_id[role_id] for role_id in role_ids]
