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

"""用户访问摘要服务

登录后返回平台权限码、已加入组织及其组织内权限码，并持久化当前组织选择。
权限码全部来自角色授予，不产出任何计划权益。
"""
from dataclasses import dataclass
from typing import Callable, List, Optional

from app.application.errors.exceptions import BadRequestError, NotFoundError
from app.core.i18n import localized
from app.domain.identity.models.organization import Organization, OrganizationMemberStatus
from app.domain.identity.models.role import Role, UserRoleAssignment
from app.domain.identity.models.user import User
from app.domain.identity.services.access_resolver import (
    SCOPE_ORGANIZATION,
    SCOPE_PLATFORM,
    resolve_platform_user_permission_codes,
    resolve_scoped_permission_codes,
)
from app.domain.ports.storage.uow import IUnitOfWork


@dataclass(frozen=True)
class OrganizationRoleBrief:
    """组织内角色摘要"""

    role_id: str
    key: str
    name: str


@dataclass(frozen=True)
class OrganizationAccess:
    """单个组织的访问摘要"""

    org_id: str
    name: str
    slug: str
    status: str
    roles: List[OrganizationRoleBrief]
    permissions: List[str]
    is_owner: bool
    is_manager: bool


@dataclass(frozen=True)
class UserAccess:
    """用户平台与组织访问摘要"""

    user: User
    platform_permissions: List[str]
    organizations: List[OrganizationAccess]
    active_org_id: Optional[str]

    @property
    def manageable_org_ids(self) -> List[str]:
        """返回可管理（owner/admin）的组织 ID 列表"""
        return [org.org_id for org in self.organizations if org.is_manager]


class UserAccessService:
    """用户访问摘要服务"""

    def __init__(self, uow_factory: Callable[[], IUnitOfWork]) -> None:
        """构造函数

        Args:
            uow_factory: 工作单元工厂
        """
        self._uow_factory = uow_factory

    async def get_access(self, user_id: str) -> UserAccess:
        """读取用户平台权限与组织摘要

        Args:
            user_id: 用户 ID

        Returns:
            用户访问摘要

        Raises:
            NotFoundError: 用户不存在
        """
        async with self._uow_factory() as uow:
            user = await uow.user.get_by_id(user_id)
            if user is None:
                raise NotFoundError(localized("User not found"))
            assignments = await uow.access_control.list_user_assignments(user_id)
            platform_roles = await uow.access_control.list_platform_roles()
            all_codes = [item.code for item in await uow.access_control.list_permissions()]
            organizations = await uow.organization.list_by_user(user_id)
            memberships = {}
            for organization in organizations:
                member = await uow.organization.get_member(organization.id, user_id)
                if member is not None and member.status is OrganizationMemberStatus.ACTIVE:
                    memberships[organization.id] = member

        platform_role = next(
            (role for role in platform_roles if role.key == user.role.value),
            None,
        )
        platform_user_codes = resolve_platform_user_permission_codes(platform_roles)
        platform_codes = resolve_scoped_permission_codes(
            platform_role=user.role.value,
            platform_role_codes=platform_role.permission_codes if platform_role else [],
            assignments=assignments,
            scope=SCOPE_PLATFORM,
            all_permission_codes=all_codes,
        )

        org_access: List[OrganizationAccess] = []
        for organization in organizations:
            if organization.id not in memberships:
                continue
            org_access.append(self._build_org_access(
                user=user,
                organization=organization,
                assignments=assignments,
                platform_role=platform_role,
                platform_user_codes=platform_user_codes,
                all_codes=all_codes,
            ))

        active_org_id = (
            user.active_org_id
            if any(org.org_id == user.active_org_id for org in org_access)
            else None
        )
        return UserAccess(
            user=user,
            platform_permissions=platform_codes,
            organizations=org_access,
            active_org_id=active_org_id,
        )

    async def list_organizations(self, user_id: str) -> List[OrganizationAccess]:
        """读取用户已加入组织摘要

        Args:
            user_id: 用户 ID
        """
        return (await self.get_access(user_id)).organizations

    async def set_active_organization(
        self, user_id: str, org_id: Optional[str],
    ) -> UserAccess:
        """切换当前组织并持久化

        Args:
            user_id: 用户 ID
            org_id: 目标组织 ID；None 表示回到平台作用域

        Returns:
            更新后的访问摘要

        Raises:
            NotFoundError: 用户不存在
            BadRequestError: 目标组织不是当前用户的有效成员
        """
        async with self._uow_factory() as uow:
            user = await uow.user.get_by_id(user_id)
            if user is None:
                raise NotFoundError(localized("User not found"))
            if org_id is not None:
                member = await uow.organization.get_member(org_id, user_id)
                if member is None or member.status is not OrganizationMemberStatus.ACTIVE:
                    raise BadRequestError(localized(
                        "You are not an active member of this organization",
                    ))
            user.active_org_id = org_id
            await uow.user.save(user)
        return await self.get_access(user_id)

    def _build_org_access(
        self,
        user: User,
        organization: Organization,
        assignments: List[UserRoleAssignment],
        platform_role: Optional[Role],
        platform_user_codes: List[str],
        all_codes: List[str],
    ) -> OrganizationAccess:
        """构造单个组织的访问摘要

        Args:
            user: 用户
            organization: 组织
            assignments: 全部角色授予
            platform_role: 平台角色记录
            platform_user_codes: 平台内置 user 角色权限码（组织 asset 码上限）
            all_codes: 全量权限码
        """
        org_assignments = [
            assignment for assignment in assignments
            if assignment.org_id == organization.id
        ]
        permissions = resolve_scoped_permission_codes(
            platform_role=user.role.value,
            platform_role_codes=platform_role.permission_codes if platform_role else [],
            assignments=assignments,
            org_id=organization.id,
            scope=SCOPE_ORGANIZATION,
            all_permission_codes=all_codes,
            platform_user_codes=platform_user_codes,
        )
        roles = [
            OrganizationRoleBrief(
                role_id=assignment.role.id,
                key=assignment.role.key,
                name=assignment.role.name,
            )
            for assignment in org_assignments
        ]
        role_keys = {role.key for role in roles}
        is_owner = organization.owner_user_id == user.id or "owner" in role_keys
        is_manager = is_owner or "admin" in role_keys
        return OrganizationAccess(
            org_id=organization.id,
            name=organization.name,
            slug=organization.slug,
            status=organization.status.value,
            roles=roles,
            permissions=permissions,
            is_owner=is_owner,
            is_manager=is_manager,
        )
