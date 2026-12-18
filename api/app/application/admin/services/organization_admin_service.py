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

"""组织管理子服务：组织 CRUD、成员增删与组织订阅。"""
import re
from datetime import datetime
from typing import Dict, List, Optional, Tuple

from app.application.admin.base import (
    AdminSubService,
    ensure_permission_subset,
    iso_utc,
    parse_iso_datetime,
    require_organization_access,
)
from app.application.admin.models import (
    AdminOrgMemberItem,
    AdminOrganizationItem,
    AdminOrganizationRoleBrief,
    AdminOrgUserCandidate,
    AdminSubscriptionItem,
    PaginationMeta,
)
from app.application.errors.exceptions import (
    BadRequestError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
)
from app.application.identity.authz_audit_service import record_authz_event
from app.core.i18n import localized
from app.domain.identity.models.organization import (
    Organization,
    OrganizationMember,
    OrganizationMemberStatus,
    OrganizationStatus,
)
from app.domain.identity.models.role import Role
from app.domain.identity.models.user import User, UserRole
from app.domain.identity.services.access_resolver import resolve_manageable_org_ids
from app.domain.subscription.models.plan import Plan, Subscription, SubscriptionSubjectType
from app.application.admin.services.subscription_grant_service import SubscriptionGrantService

_SLUG_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]{1,63}$")


class OrganizationAdminService(AdminSubService):
    """组织管理子服务"""

    async def list_organizations(
        self, page: int = 1, page_size: int = 20,
        search: Optional[str] = None, status: Optional[str] = None,
    ) -> Tuple[List[AdminOrganizationItem], PaginationMeta]:
        """分页查询组织

        Args:
            page: 页码
            page_size: 每页数量
            search: 名称或 slug 关键词
            status: 组织状态
        """
        page = max(1, page)
        page_size = max(1, min(page_size, 100))
        offset = (page - 1) * page_size

        async with self._uow_factory() as uow:
            organizations, total = await uow.organization.list_paginated(
                offset, page_size, search=search, status=status,
            )
            org_ids = [org.id for org in organizations]
            member_counts = await uow.organization.count_members_by_org_ids(org_ids)
            plan_keys = await uow.subscription.list_active_plan_keys(
                SubscriptionSubjectType.ORG.value, org_ids,
            )
            plan_names = await self._plan_names(uow, plan_keys.values())
            items = []
            for org in organizations:
                owner = await uow.user.get_by_id(org.owner_user_id)
                items.append(self._to_item(
                    org,
                    member_count=member_counts.get(org.id, 0),
                    plan_key=plan_keys.get(org.id),
                    plan_name=plan_names.get(plan_keys.get(org.id, "")),
                    owner_username=owner.username if owner else None,
                ))

        total_pages = (total + page_size - 1) // page_size if page_size else 0
        return items, PaginationMeta(
            page=page, page_size=page_size, total=total, total_pages=total_pages,
        )

    async def create_organization(
        self,
        slug: str,
        name: str,
        description: str = "",
        owner_user_id: str = "",
        plan_key: Optional[str] = None,
        operator_id: Optional[str] = None,
    ) -> AdminOrganizationItem:
        """新建组织，自动把属主加为成员并授予 owner 角色

        Args:
            slug: 组织唯一标识
            name: 组织名称
            description: 组织描述
            owner_user_id: 属主用户 ID
            plan_key: 初始订阅计划
            operator_id: 操作者 ID
        """
        normalized_slug = slug.strip().lower()
        normalized_name = name.strip()
        if not _SLUG_PATTERN.match(normalized_slug):
            raise BadRequestError(
                "Slug must be 2-64 characters of lowercase letters, digits or hyphens",
            )
        if not normalized_name:
            raise BadRequestError("An organization name is required")

        async with self._uow_factory() as uow:
            if await uow.organization.get_by_slug(normalized_slug):
                raise ConflictError(localized("Organization slug [{slug}] already exists", slug=normalized_slug))
            owner = await uow.user.get_by_id(owner_user_id)
            if not owner:
                raise BadRequestError("The organization owner does not exist")
            if owner.role is not UserRole.USER:
                raise BadRequestError("Only standard users can own an organization")
            plan = None
            if plan_key:
                plan = await SubscriptionGrantService(self._uow_factory).validate_subscription_plan(
                    uow, plan_key, "org",
                )

            organization = Organization(
                slug=normalized_slug,
                name=normalized_name,
                description=description.strip(),
                owner_user_id=owner_user_id,
            )
            await uow.organization.save(organization)
            await uow.organization.add_member(OrganizationMember(
                org_id=organization.id, user_id=owner_user_id, invited_by=operator_id,
            ))
            owner_role = await self._system_role(uow, "owner")
            if owner_role is not None:
                await uow.access_control.set_user_roles(
                    owner_user_id, organization.id, [owner_role.id], operator_id,
                )
                await uow.user.bump_authz_version([owner_user_id])
            if plan_key:
                subscription = await self._assign_subscription(
                    uow, organization.id, plan_key, None, operator_id,
                )
                await SubscriptionGrantService(self._uow_factory).replace_cycle_grant(
                    uow, "org", organization.id, subscription, plan,
                )

        return self._to_item(
            organization, member_count=1, plan_key=plan_key,
            plan_name=plan.name if plan else None, owner_username=owner.username,
        )

    async def update_organization(
        self, org_id: str,
        name: Optional[str] = None,
        description: Optional[str] = None,
        status: Optional[str] = None,
        owner_user_id: Optional[str] = None,
        slug: Optional[str] = None,
        operator: Optional[User] = None,
    ) -> AdminOrganizationItem:
        """更新组织基本信息

        Args:
            org_id: 组织 ID
            name: 组织名称
            description: 组织描述
            status: 组织状态
            owner_user_id: 新属主用户 ID
            slug: 组织唯一标识
            operator: 操作者；传入时校验组织作用域权限
        """
        async with self._uow_factory() as uow:
            if operator is not None:
                organization = await require_organization_access(
                    uow, operator, org_id, "org.write",
                )
            else:
                organization = await uow.organization.get_by_id(org_id)
            if not organization:
                raise NotFoundError(localized("Organization [{org_id}] not found", org_id=org_id))
            if slug is not None:
                normalized_slug = slug.strip().lower()
                if not _SLUG_PATTERN.match(normalized_slug):
                    raise BadRequestError(
                        "Slug must be 2-64 characters of lowercase letters, digits or hyphens",
                    )
                if normalized_slug != organization.slug:
                    existing = await uow.organization.get_by_slug(normalized_slug)
                    if existing is not None and existing.id != org_id:
                        raise ConflictError(localized(
                            "Organization slug [{slug}] already exists", slug=normalized_slug,
                        ))
                    organization.slug = normalized_slug
            if name is not None:
                normalized_name = name.strip()
                if not normalized_name:
                    raise BadRequestError("An organization name is required")
                organization.name = normalized_name
            if description is not None:
                organization.description = description.strip()
            if status is not None:
                if status not in ("active", "archived"):
                    raise BadRequestError("Organization status must be active or archived")
                organization.status = OrganizationStatus(status)
            owner_username = None
            if owner_user_id is not None and owner_user_id != organization.owner_user_id:
                if operator is not None and operator.role is not UserRole.SUPER_ADMIN:
                    if operator.id != organization.owner_user_id:
                        raise ForbiddenError(
                            localized("Only the organization owner can transfer ownership"),
                        )
                new_owner = await uow.user.get_by_id(owner_user_id)
                if not new_owner:
                    raise BadRequestError("The organization owner does not exist")
                if new_owner.role is not UserRole.USER:
                    raise BadRequestError("Only standard users can own an organization")
                if not await uow.organization.get_member(org_id, owner_user_id):
                    await uow.organization.add_member(OrganizationMember(
                        org_id=org_id, user_id=owner_user_id,
                    ))
                await self._transfer_owner_roles(
                    uow, org_id, organization.owner_user_id, owner_user_id,
                )
                organization.owner_user_id = owner_user_id
                owner_username = new_owner.username
            await uow.organization.save(organization)
            member_count = await uow.organization.count_members(org_id)
            plan_keys = await uow.subscription.list_active_plan_keys(
                SubscriptionSubjectType.ORG.value, [org_id],
            )
            plan_names = await self._plan_names(uow, plan_keys.values())

        return self._to_item(
            organization,
            member_count=member_count,
            plan_key=plan_keys.get(org_id),
            plan_name=plan_names.get(org_id),
            owner_username=owner_username,
        )

    async def delete_organization(self, org_id: str, operator: User) -> None:
        """删除组织及其组织内授权数据

        仅超级管理员可调用；成员、组织角色与角色授予由数据库级联清理，
        组织订阅显式删除，成员授权快照版本递增使旧缓存失效。

        Args:
            org_id: 组织 ID
            operator: 操作者；必须为超级管理员
        """
        if operator.role is not UserRole.SUPER_ADMIN:
            raise ForbiddenError(localized("Only super admins can delete organizations"))

        async with self._uow_factory() as uow:
            organization = await uow.organization.get_by_id(org_id)
            if not organization:
                raise NotFoundError(localized("Organization [{org_id}] not found", org_id=org_id))
            members = await uow.organization.list_members(org_id)
            member_ids = [member.user_id for member in members]

            await uow.organization.delete(org_id)
            await uow.subscription.delete_by_subject(
                SubscriptionSubjectType.ORG.value, org_id,
            )
            if member_ids:
                await uow.user.bump_authz_version(member_ids)
            await record_authz_event(
                uow,
                action="organization.delete",
                target_type="organization",
                operator=operator,
                org_id=org_id,
                target_id=org_id,
                detail={"name": organization.name, "member_count": len(member_ids)},
            )

    async def list_members(
        self, org_id: str, operator: Optional[User] = None,
    ) -> List[AdminOrgMemberItem]:
        """查询组织成员与组织内角色

        Args:
            org_id: 组织 ID
            operator: 操作者；传入时校验组织作用域权限
        """
        async with self._uow_factory() as uow:
            if operator is not None:
                organization = await require_organization_access(uow, operator, org_id, "org.read")
            else:
                organization = await uow.organization.get_by_id(org_id)
            if not organization:
                raise NotFoundError(localized("Organization [{org_id}] not found", org_id=org_id))
            members = await uow.organization.list_members(org_id)
            roles = await uow.access_control.list_roles(org_id)
            grants = await uow.access_control.list_grants_by_org(org_id)

            role_by_id = {role.id: role for role in roles}
            role_ids_by_user: dict[str, List[str]] = {}
            for grant in grants:
                role_ids_by_user.setdefault(grant.user_id, []).append(grant.role_id)

            items: List[AdminOrgMemberItem] = []
            for member in members:
                user = await uow.user.get_by_id(member.user_id)
                if not user:
                    continue
                role_ids = sorted(role_ids_by_user.get(member.user_id, []))
                items.append(AdminOrgMemberItem(
                    user_id=user.id,
                    username=user.username,
                    display_name=user.display_name,
                    email=user.email,
                    platform_role=user.role.value,
                    member_status=member.status.value,
                    role_ids=role_ids,
                    roles=[
                        AdminOrganizationRoleBrief(
                            role_id=role_id,
                            key=role_by_id[role_id].key,
                            name=role_by_id[role_id].name,
                        )
                        for role_id in role_ids if role_id in role_by_id
                    ],
                    joined_at=iso_utc(member.joined_at),
                ))
        return items

    async def add_member(
        self, org_id: str, user_id: str,
        role_ids: List[str], operator_id: Optional[str] = None,
        operator: Optional[User] = None,
    ) -> AdminOrgMemberItem:
        """添加组织成员并授予组织内角色

        Args:
            org_id: 组织 ID
            user_id: 用户 ID
            role_ids: 组织内角色 ID 列表
            operator_id: 操作者 ID
            operator: 操作者；传入时校验组织作用域权限
        """
        async with self._uow_factory() as uow:
            if operator is not None:
                organization = await require_organization_access(
                    uow, operator, org_id, "org.member.invite",
                )
            else:
                organization = await uow.organization.get_by_id(org_id)
            if not organization:
                raise NotFoundError(localized("Organization [{org_id}] not found", org_id=org_id))
            user = await uow.user.get_by_id(user_id)
            if not user:
                raise NotFoundError(localized("User [{user_id}] not found", user_id=user_id))
            if user.role is not UserRole.USER:
                raise BadRequestError("Only standard users can join an organization")
            if await uow.organization.get_member(org_id, user_id):
                raise ConflictError("The user is already a member of this organization")
            roles = await self._require_roles(uow, org_id, role_ids)
            if operator is not None:
                await ensure_permission_subset(
                    uow, operator, org_id,
                    {code for role in roles for code in role.permission_codes},
                )

            await uow.organization.add_member(OrganizationMember(
                org_id=org_id, user_id=user_id, invited_by=operator_id,
            ))
            await uow.access_control.set_user_roles(
                user_id, org_id, [role.id for role in roles], operator_id,
            )
            await uow.user.bump_authz_version([user_id])
            await record_authz_event(
                uow,
                action="member.add",
                target_type="member",
                operator=operator,
                org_id=org_id,
                target_id=user_id,
                target_user_id=user_id,
                detail={"role_ids": [role.id for role in roles]},
            )

        return AdminOrgMemberItem(
            user_id=user.id,
            username=user.username,
            display_name=user.display_name,
            email=user.email,
            platform_role=user.role.value,
            member_status="active",
            role_ids=[role.id for role in roles],
            roles=[
                AdminOrganizationRoleBrief(role_id=role.id, key=role.key, name=role.name)
                for role in roles
            ],
            joined_at=None,
        )

    async def remove_member(
        self, org_id: str, user_id: str, operator: Optional[User] = None,
    ) -> None:
        """移除组织成员并撤销其组织内角色

        Args:
            org_id: 组织 ID
            user_id: 用户 ID
            operator: 操作者；传入时校验组织作用域权限
        """
        async with self._uow_factory() as uow:
            if operator is not None:
                organization = await require_organization_access(
                    uow, operator, org_id, "org.member.remove",
                )
            else:
                organization = await uow.organization.get_by_id(org_id)
            if not organization:
                raise NotFoundError(localized("Organization [{org_id}] not found", org_id=org_id))
            if organization.owner_user_id == user_id:
                raise BadRequestError(
                    "The organization owner cannot be removed; transfer ownership first",
                )
            if not await uow.organization.get_member(org_id, user_id):
                raise NotFoundError("The user is not a member of this organization")
            await uow.organization.remove_member(org_id, user_id)
            await uow.access_control.set_user_roles(user_id, org_id, [])
            await uow.user.bump_authz_version([user_id])
            await record_authz_event(
                uow,
                action="member.remove",
                target_type="member",
                operator=operator,
                org_id=org_id,
                target_id=user_id,
                target_user_id=user_id,
            )

    async def search_candidates(
        self, org_id: str, operator: User,
        search: Optional[str] = None, exact: Optional[str] = None,
        page: int = 1, page_size: int = 20,
    ) -> Tuple[List[AdminOrgUserCandidate], PaginationMeta]:
        """搜索可加入组织的普通用户

        Args:
            org_id: 组织 ID
            operator: 操作者
            search: 用户名/手机号/显示名关键词
            exact: 用户名或手机号精确匹配
            page: 页码
            page_size: 每页数量
        """
        page = max(1, page)
        page_size = max(1, min(page_size, 100))
        normalized_exact = exact.strip() if exact else None
        async with self._uow_factory() as uow:
            await require_organization_access(uow, operator, org_id, "org.member.invite")
            users, total = await uow.user.get_all_paginated(
                (page - 1) * page_size, page_size,
                role=UserRole.USER.value, search=search, exact=normalized_exact or None,
            )
            members = await uow.organization.list_members(org_id)
            member_ids = {member.user_id for member in members}
        items = [
            AdminOrgUserCandidate(
                user_id=user.id,
                username=user.username,
                display_name=user.display_name,
                email=user.email,
            )
            for user in users
            if user.role is UserRole.USER and user.id not in member_ids
        ]
        total_pages = (total + page_size - 1) // page_size if page_size else 0
        return items, PaginationMeta(
            page=page, page_size=page_size, total=total, total_pages=total_pages,
        )

    async def get_organization(
        self, org_id: str, operator: User,
    ) -> AdminOrganizationItem:
        """查询单个组织详情（组织作用域）

        Args:
            org_id: 组织 ID
            operator: 操作者
        """
        async with self._uow_factory() as uow:
            organization = await require_organization_access(uow, operator, org_id, "org.read")
            member_count = await uow.organization.count_members(org_id)
            plan_keys = await uow.subscription.list_active_plan_keys(
                SubscriptionSubjectType.ORG.value, [org_id],
            )
            plan_names = await self._plan_names(uow, plan_keys.values())
            owner = await uow.user.get_by_id(organization.owner_user_id)
        return self._to_item(
            organization,
            member_count=member_count,
            plan_key=plan_keys.get(org_id),
            plan_name=plan_names.get(org_id),
            owner_username=owner.username if owner else None,
        )

    async def list_my_organizations(self, operator: User) -> List[AdminOrganizationItem]:
        """查询当前用户可管理的组织（owner/admin）

        Args:
            operator: 操作者
        """
        async with self._uow_factory() as uow:
            if operator.role is UserRole.SUPER_ADMIN:
                organizations, _total = await uow.organization.list_paginated(0, 1000)
            else:
                assignments = await uow.access_control.list_user_assignments(operator.id)
                manager_ids = resolve_manageable_org_ids(assignments)
                organizations = []
                for org_id in sorted(manager_ids):
                    member = await uow.organization.get_member(org_id, operator.id)
                    if member is None or member.status is not OrganizationMemberStatus.ACTIVE:
                        continue
                    organization = await uow.organization.get_by_id(org_id)
                    if organization is not None:
                        organizations.append(organization)
            org_ids = [org.id for org in organizations]
            member_counts = await uow.organization.count_members_by_org_ids(org_ids)
            plan_keys = await uow.subscription.list_active_plan_keys(
                SubscriptionSubjectType.ORG.value, org_ids,
            )
            plan_names = await self._plan_names(uow, plan_keys.values())
            items: List[AdminOrganizationItem] = []
            for organization in organizations:
                owner = await uow.user.get_by_id(organization.owner_user_id)
                items.append(self._to_item(
                    organization,
                    member_count=member_counts.get(organization.id, 0),
                    plan_key=plan_keys.get(organization.id),
                    plan_name=plan_names.get(plan_keys.get(organization.id, "")),
                    owner_username=owner.username if owner else None,
                ))
        return items

    async def update_member_roles(
        self, org_id: str, user_id: str, role_ids: List[str], operator: User,
    ) -> AdminOrgMemberItem:
        """覆盖组织成员的组织内角色

        Args:
            org_id: 组织 ID
            user_id: 用户 ID
            role_ids: 组织内角色 ID 列表
            operator: 操作者
        """
        async with self._uow_factory() as uow:
            organization = await require_organization_access(
                uow, operator, org_id, "org.user.write",
            )
            member = await uow.organization.get_member(org_id, user_id)
            if member is None or member.status is not OrganizationMemberStatus.ACTIVE:
                raise NotFoundError("The user is not an active member of this organization")
            if user_id == organization.owner_user_id:
                raise BadRequestError("The organization owner roles cannot be changed")
            roles = await self._require_roles(uow, org_id, role_ids)
            if any(role.key == "owner" for role in roles):
                raise BadRequestError("The owner role can only be assigned by transferring ownership")
            await ensure_permission_subset(
                uow, operator, org_id,
                {code for role in roles for code in role.permission_codes},
            )
            await uow.access_control.set_user_roles(
                user_id, org_id, [role.id for role in roles], operator.id,
            )
            await uow.user.bump_authz_version([user_id])
            await record_authz_event(
                uow,
                action="member.role_update",
                target_type="member",
                operator=operator,
                org_id=org_id,
                target_id=user_id,
                target_user_id=user_id,
                detail={"role_ids": [role.id for role in roles]},
            )
            user = await uow.user.get_by_id(user_id)
        if user is None:
            raise NotFoundError(localized("User [{user_id}] not found", user_id=user_id))
        return AdminOrgMemberItem(
            user_id=user.id,
            username=user.username,
            display_name=user.display_name,
            email=user.email,
            platform_role=user.role.value,
            member_status=member.status.value,
            role_ids=[role.id for role in roles],
            roles=[
                AdminOrganizationRoleBrief(role_id=role.id, key=role.key, name=role.name)
                for role in roles
            ],
            joined_at=iso_utc(member.joined_at),
        )

    async def assign_subscription(
        self, org_id: str, plan_key: str,
        current_period_end: Optional[str] = None,
        operator_id: Optional[str] = None,
    ) -> AdminSubscriptionItem:
        """分配/变更组织订阅

        Args:
            org_id: 组织 ID
            plan_key: 计划标识
            current_period_end: 当前周期结束时间（ISO8601）
            operator_id: 操作者 ID
        """
        async with self._uow_factory() as uow:
            organization = await uow.organization.get_by_id(org_id)
            if not organization:
                raise NotFoundError(localized("Organization [{org_id}] not found", org_id=org_id))
            plan = await SubscriptionGrantService(self._uow_factory).validate_subscription_plan(
                uow, plan_key, "org",
            )
            subscription = await self._assign_subscription(
                uow, org_id, plan_key,
                parse_iso_datetime(current_period_end), operator_id,
            )
            await SubscriptionGrantService(self._uow_factory).replace_cycle_grant(
                uow, "org", org_id, subscription, plan,
            )
        return self._subscription_item(subscription)

    # ==================== 内部工具方法 ====================

    @staticmethod
    async def _transfer_owner_roles(uow, org_id: str, old_owner_id: str, new_owner_id: str) -> None:
        """转移组织所有者角色

        Args:
            uow: 工作单元
            org_id: 组织 ID
            old_owner_id: 原属主用户 ID
            new_owner_id: 新属主用户 ID
        """
        owner_role = await OrganizationAdminService._system_role(uow, "owner")
        if owner_role is None:
            return
        old_ids = await uow.access_control.list_assigned_role_ids(old_owner_id, org_id)
        new_ids = await uow.access_control.list_assigned_role_ids(new_owner_id, org_id)
        await uow.access_control.set_user_roles(
            old_owner_id, org_id,
            [role_id for role_id in old_ids if role_id != owner_role.id],
        )
        await uow.access_control.set_user_roles(
            new_owner_id, org_id,
            sorted({*new_ids, owner_role.id}),
        )
        await uow.user.bump_authz_version([old_owner_id, new_owner_id])

    @staticmethod
    async def _plan_names(uow, plan_keys) -> Dict[str, str]:
        """批量解析计划标识对应的计划名称

        Args:
            uow: 工作单元
            plan_keys: 计划标识集合
        """
        keys = {key for key in plan_keys if key}
        if not keys:
            return {}
        plans = await uow.subscription.list_plans()
        return {plan.key: plan.name for plan in plans if plan.key in keys}

    @staticmethod
    def _to_item(
        organization: Organization,
        member_count: int,
        plan_key: Optional[str],
        owner_username: Optional[str],
        plan_name: Optional[str] = None,
    ) -> AdminOrganizationItem:
        """组织领域模型转管理端列表项"""
        return AdminOrganizationItem(
            org_id=organization.id,
            slug=organization.slug,
            name=organization.name,
            description=organization.description,
            owner_user_id=organization.owner_user_id,
            owner_username=owner_username,
            status=organization.status.value,
            member_count=member_count,
            plan_key=plan_key,
            plan_name=plan_name,
            created_at=iso_utc(organization.created_at),
        )

    @staticmethod
    async def _system_role(uow, key: str) -> Optional[Role]:
        """按 key 取系统内置角色

        Args:
            uow: 工作单元
            key: 角色标识
        """
        roles = await uow.access_control.list_roles(None)
        return next((role for role in roles if role.key == key), None)

    @staticmethod
    async def _require_roles(uow, org_id: str, role_ids: List[str]) -> List[Role]:
        """校验角色存在且属于该组织（或为系统内置模板）

        Args:
            uow: 工作单元
            org_id: 组织 ID
            role_ids: 角色 ID 列表
        """
        if not role_ids:
            return []
        available = await uow.access_control.list_roles(org_id)
        by_id = {role.id: role for role in available}
        missing = [role_id for role_id in role_ids if role_id not in by_id]
        if missing:
            raise BadRequestError(
                localized("Role [{role_id}] does not belong to this organization", role_id=missing[0]),
            )
        return [by_id[role_id] for role_id in role_ids]

    @staticmethod
    async def _assign_subscription(
        uow, org_id: str, plan_key: str,
        current_period_end: Optional[datetime] = None,
        operator_id: Optional[str] = None,
    ) -> Subscription:
        """写入组织订阅并返回订阅对象

        Args:
            uow: 工作单元
            org_id: 组织 ID
            plan_key: 计划标识
            current_period_end: 周期结束时间
            operator_id: 操作者 ID
        """
        from datetime import datetime, timezone

        subscription = Subscription(
            subject_type=SubscriptionSubjectType.ORG,
            subject_id=org_id,
            plan_key=plan_key,
            started_at=datetime.now(timezone.utc).replace(tzinfo=None),
            current_period_end=current_period_end,
            created_by=operator_id,
        )
        await uow.subscription.save_subscription(subscription)
        return subscription

    @staticmethod
    def _subscription_item(subscription: Subscription) -> AdminSubscriptionItem:
        """订阅领域模型转管理端 DTO"""
        return AdminSubscriptionItem(
            subject_type=subscription.subject_type.value,
            subject_id=subscription.subject_id,
            plan_key=subscription.plan_key,
            status=subscription.status.value,
            started_at=iso_utc(subscription.started_at),
            current_period_end=iso_utc(subscription.current_period_end),
        )
