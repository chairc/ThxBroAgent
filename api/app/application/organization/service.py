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

"""组织控制台门面。

复用既有 `OrganizationAdminService` 与 `AccessAdminService`（同一套领域规则与
UoW），只暴露组织作用域用例；不经过 `AdminService` 门面，也不复制 CRUD。
"""
from typing import Callable, List, Optional, Tuple

from app.application.admin.models import (
    AdminOrgMemberItem,
    AdminOrganizationItem,
    AdminOrgUserCandidate,
    AdminPermissionListResponse,
    AdminRoleItem,
)
from app.application.admin.services.access_admin_service import AccessAdminService
from app.application.admin.services.organization_admin_service import OrganizationAdminService
from app.domain.identity.models.user import User
from app.domain.ports.storage.session_prompt_cache import ISessionPromptCache
from app.domain.ports.storage.uow import IUnitOfWork


class OrganizationConsoleService:
    """组织控制台服务（仅组织作用域）"""

    def __init__(
            self,
            uow_factory: Callable[[], IUnitOfWork],
            prompt_cache: Optional[ISessionPromptCache] = None,
    ) -> None:
        """装配组织与访问子服务

        Args:
            uow_factory: 工作单元工厂
            prompt_cache: 会话提示词缓存（透传给子服务）
        """
        self._organizations = OrganizationAdminService(uow_factory, prompt_cache)
        self._access = AccessAdminService(uow_factory, prompt_cache)

    async def list_manageable(self, operator: User) -> List[AdminOrganizationItem]:
        """列出当前用户可管理的组织

        Args:
            operator: 当前用户

        Returns:
            owner/admin 身份加入的组织列表
        """
        return await self._organizations.list_my_organizations(operator=operator)

    async def get(self, org_id: str, operator: User) -> AdminOrganizationItem:
        """读取组织详情

        Args:
            org_id: 组织 ID
            operator: 当前用户
        """
        return await self._organizations.get_organization(org_id=org_id, operator=operator)

    async def update(
            self,
            org_id: str,
            operator: User,
            name: Optional[str] = None,
            description: Optional[str] = None,
            status: Optional[str] = None,
            owner_user_id: Optional[str] = None,
    ) -> AdminOrganizationItem:
        """更新组织信息

        Args:
            org_id: 组织 ID
            operator: 当前用户
            name: 组织名称
            description: 组织描述
            status: 组织状态
            owner_user_id: 新属主用户 ID
        """
        return await self._organizations.update_organization(
            org_id=org_id,
            name=name,
            description=description,
            status=status,
            owner_user_id=owner_user_id,
            operator=operator,
        )

    async def list_members(self, org_id: str, operator: User) -> List[AdminOrgMemberItem]:
        """读取组织成员

        Args:
            org_id: 组织 ID
            operator: 当前用户
        """
        return await self._organizations.list_members(org_id=org_id, operator=operator)

    async def add_member(
            self, org_id: str, user_id: str, role_ids: List[str], operator: User,
    ) -> AdminOrgMemberItem:
        """添加组织成员

        Args:
            org_id: 组织 ID
            user_id: 目标用户 ID
            role_ids: 组织内角色 ID
            operator: 当前用户
        """
        return await self._organizations.add_member(
            org_id=org_id,
            user_id=user_id,
            role_ids=role_ids,
            operator_id=operator.id,
            operator=operator,
        )

    async def update_member_roles(
            self, org_id: str, user_id: str, role_ids: List[str], operator: User,
    ) -> AdminOrgMemberItem:
        """覆盖成员的组织内角色

        Args:
            org_id: 组织 ID
            user_id: 目标用户 ID
            role_ids: 组织内角色 ID
            operator: 当前用户
        """
        return await self._organizations.update_member_roles(
            org_id=org_id, user_id=user_id, role_ids=role_ids, operator=operator,
        )

    async def remove_member(self, org_id: str, user_id: str, operator: User) -> None:
        """移除组织成员

        Args:
            org_id: 组织 ID
            user_id: 目标用户 ID
            operator: 当前用户
        """
        await self._organizations.remove_member(
            org_id=org_id, user_id=user_id, operator=operator,
        )

    async def search_candidates(
            self,
            org_id: str,
            operator: User,
            search: Optional[str] = None,
            exact: Optional[str] = None,
            page: int = 1,
            page_size: int = 20,
    ) -> Tuple[List[AdminOrgUserCandidate], object]:
        """搜索可加入组织的普通用户

        Args:
            org_id: 组织 ID
            operator: 当前用户
            search: 关键词
            exact: 用户名或手机号精确匹配
            page: 页码
            page_size: 每页数量
        """
        return await self._organizations.search_candidates(
            org_id=org_id,
            operator=operator,
            search=search,
            exact=exact,
            page=page,
            page_size=page_size,
        )

    async def list_permissions(self, org_id: str, operator: User) -> AdminPermissionListResponse:
        """读取组织可配置权限目录（服务端白名单）

        Args:
            org_id: 组织 ID
            operator: 当前用户
        """
        return await self._access.list_organization_permissions(
            org_id=org_id, operator=operator,
        )

    async def list_roles(self, org_id: str, operator: User) -> List[AdminRoleItem]:
        """读取组织角色

        Args:
            org_id: 组织 ID
            operator: 当前用户
        """
        return await self._access.list_roles(
            org_id=org_id, scope="organization", operator=operator,
        )

    async def create_role(
            self,
            org_id: str,
            operator: User,
            key: str,
            name: str,
            description: str = "",
            permission_codes: Optional[List[str]] = None,
    ) -> AdminRoleItem:
        """创建自定义组织角色

        Args:
            org_id: 组织 ID
            operator: 当前用户
            key: 角色标识
            name: 角色名称
            description: 角色描述
            permission_codes: 权限码子集
        """
        return await self._access.create_role(
            org_id=org_id,
            key=key,
            name=name,
            description=description,
            permission_codes=permission_codes,
            operator=operator,
        )

    async def update_role(
            self,
            org_id: str,
            role_id: str,
            operator: User,
            name: Optional[str] = None,
            description: Optional[str] = None,
            permission_codes: Optional[List[str]] = None,
    ) -> AdminRoleItem:
        """更新组织角色

        Args:
            org_id: 组织 ID
            role_id: 角色 ID
            operator: 当前用户
            name: 角色名称
            description: 角色描述
            permission_codes: 权限码子集
        """
        return await self._access.update_role(
            role_id=role_id,
            name=name,
            description=description,
            permission_codes=permission_codes,
            org_id=org_id,
            operator=operator,
        )

    async def delete_role(self, org_id: str, role_id: str, operator: User) -> None:
        """删除自定义组织角色

        Args:
            org_id: 组织 ID
            role_id: 角色 ID
            operator: 当前用户
        """
        await self._access.delete_role(role_id=role_id, org_id=org_id, operator=operator)
