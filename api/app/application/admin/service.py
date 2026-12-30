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

"""系统管理门面 - 按资源组合用户/资产/MCP/A2A/权限/用量子服务

三级角色体系:
- SUPER_ADMIN: 超级管理员(不可前台修改,拥有全部权限)
- ADMIN: 管理员(可管理用户和MCP/A2A配置)
- USER: 普通用户(仅可使用已授权的MCP/A2A)
"""
from app.application.admin.models import AdminA2AServerItem, AdminArchiveOrphanSkillsResponse, AdminAssetImpactResponse, AdminAssetOverviewResponse, AdminMCPServerItem, AdminOrphanAssetsResponse, AdminOwnershipTransferResponse, AdminUserItem, AdminUserServiceEnabledResponse, PaginationMeta, UserServiceUsageItem
from app.application.admin.models import (
    AdminCancelSubscriptionResult,
    AdminEffectiveAccessResponse,
    AdminOrgMemberItem,
    AdminOrganizationItem,
    AdminOrgUserCandidate,
    AdminPermissionListResponse,
    AdminPlanItem,
    AdminRoleItem,
    AdminSubscriptionItem,
)
from app.domain.app_config.models.app_config import A2AConfig, A2AServerConfig, MCPConfig, MCPServerConfig
from app.domain.identity.models.user import User
from app.domain.ports.storage.session_prompt_cache import ISessionPromptCache
from app.domain.ports.storage.uow import IUnitOfWork
from app.domain.sessions.models.session import Session
from typing import Any, Callable, Dict, List, Optional, Tuple

from app.application.admin.services.user_admin_service import UserAdminService
from app.application.admin.services.asset_admin_service import AssetAdminService
from app.application.admin.services.mcp_admin_service import MCPAdminService
from app.application.admin.services.a2a_admin_service import A2AAdminService
from app.application.admin.services.permission_admin_service import PermissionAdminService
from app.application.admin.services.usage_admin_service import UsageAdminService
from app.application.admin.services.organization_admin_service import OrganizationAdminService
from app.application.admin.services.access_admin_service import AccessAdminService
from app.application.admin.services.subscription_admin_service import SubscriptionAdminService

class AdminService:
    """系统管理服务"""

    def __init__(
            self,
            uow_factory: Callable[[], IUnitOfWork],
            prompt_cache: Optional[ISessionPromptCache] = None,
    ) -> None:
        """装配各资源子服务"""
        self._uow_factory = uow_factory
        self._prompt_cache = prompt_cache
        self._assets = AssetAdminService(uow_factory, prompt_cache)
        self._users = UserAdminService(uow_factory, self._assets, prompt_cache)
        self._mcp = MCPAdminService(uow_factory, prompt_cache)
        self._a2a = A2AAdminService(uow_factory, prompt_cache)
        self._permissions = PermissionAdminService(uow_factory, prompt_cache)
        self._usage = UsageAdminService(uow_factory, prompt_cache)
        self._organizations = OrganizationAdminService(uow_factory, prompt_cache)
        self._access = AccessAdminService(uow_factory, prompt_cache)
        self._plans = SubscriptionAdminService(uow_factory, prompt_cache)

    async def create_user(
        self, username: str, password: str, phone: str = "", email: str = "", role: str = "user",
    ) -> AdminUserItem:
        """Create a user via the user management application service."""
        return await self._users.create_user(username, password, phone, email, role)

    async def list_users(
        self, page: int = 1, page_size: int = 20,
        mcp_server: Optional[str] = None,
        a2a_server: Optional[str] = None,
        role: Optional[str] = None,
        search: Optional[str] = None,
    ) -> Tuple[List[AdminUserItem], PaginationMeta]:
        """委托至 UserAdminService。"""
        return await self._users.list_users(page=page, page_size=page_size, mcp_server=mcp_server, a2a_server=a2a_server, role=role, search=search)

    async def update_user_role(
        self, user_id: str, role: str,
    ) -> AdminUserItem:
        """委托至 UserAdminService。"""
        return await self._users.update_user_role(user_id=user_id, role=role)

    async def update_user_status(
        self, user_id: str, is_active: bool, operator_id: Optional[str] = None,
    ) -> AdminUserItem:
        """委托至 UserAdminService。"""
        return await self._users.update_user_status(user_id=user_id, is_active=is_active, operator_id=operator_id)

    async def update_user_profile(
        self, user_id: str,
        display_name: Optional[str] = None,
        phone: Optional[str] = None,
        email: Optional[str] = None,
        avatar: Optional[str] = None,
    ) -> AdminUserItem:
        """委托至 UserAdminService。"""
        return await self._users.update_user_profile(user_id=user_id, display_name=display_name, phone=phone, email=email, avatar=avatar)

    async def set_user_password(self, user_id: str, password: str) -> None:
        """委托至 UserAdminService。"""
        return await self._users.set_user_password(user_id=user_id, password=password)

    async def delete_user(
            self, user_id: str,
            confirm_user_id: Optional[str] = None,
            archive_assets: bool = False,
            revoke_inbound: bool = False,
            force_public: bool = False,
            operator_id: Optional[str] = None,
            locale: Optional[str] = None,
    ) -> Dict[str, int]:
        """委托至 UserAdminService。"""
        return await self._users.delete_user(user_id=user_id, confirm_user_id=confirm_user_id, archive_assets=archive_assets, revoke_inbound=revoke_inbound, force_public=force_public, operator_id=operator_id, locale=locale)

    async def list_user_sessions(
        self, user_id: str, operator: User,
    ) -> List[Session]:
        """委托至 UserAdminService。"""
        return await self._users.list_user_sessions(user_id=user_id, operator=operator)

    async def get_user_asset_impact(
            self, user_id: str, locale: Optional[str] = None,
    ) -> AdminAssetImpactResponse:
        """委托至 AssetAdminService。"""
        return await self._assets.get_user_asset_impact(user_id=user_id, locale=locale)

    async def get_asset_overview(
            self, page: int = 1, page_size: int = 20,
            search: Optional[str] = None, role: Optional[str] = None,
    ) -> AdminAssetOverviewResponse:
        """委托至 AssetAdminService。"""
        return await self._assets.get_asset_overview(page=page, page_size=page_size, search=search, role=role)

    async def transfer_bot(
            self, bot_id: str, to_user_id: str,
            operator_id: Optional[str] = None,
    ) -> AdminOwnershipTransferResponse:
        """委托至 AssetAdminService。"""
        return await self._assets.transfer_bot(bot_id=bot_id, to_user_id=to_user_id, operator_id=operator_id)

    async def transfer_user_mcp_server(
            self, server_name: str, to_user_id: str,
            operator_id: Optional[str] = None,
    ) -> AdminOwnershipTransferResponse:
        """委托至 AssetAdminService。"""
        return await self._assets.transfer_user_mcp_server(server_name=server_name, to_user_id=to_user_id, operator_id=operator_id)

    async def transfer_user_a2a_server(
            self, server_id: str, to_user_id: str,
            operator_id: Optional[str] = None,
    ) -> AdminOwnershipTransferResponse:
        """委托至 AssetAdminService。"""
        return await self._assets.transfer_user_a2a_server(server_id=server_id, to_user_id=to_user_id, operator_id=operator_id)

    async def get_orphan_assets(
            self, sample_limit: int = 20,
    ) -> AdminOrphanAssetsResponse:
        """委托至 AssetAdminService。"""
        return await self._assets.get_orphan_assets(sample_limit=sample_limit)

    async def archive_orphan_skills(
            self, operator_id: Optional[str] = None,
    ) -> AdminArchiveOrphanSkillsResponse:
        """委托至 AssetAdminService。"""
        return await self._assets.archive_orphan_skills(operator_id=operator_id)

    async def list_mcp_servers(self) -> List[AdminMCPServerItem]:
        """委托至 MCPAdminService。"""
        return await self._mcp.list_mcp_servers()

    async def get_mcp_server_tools(
        self, server_name: str, user_api_key: Optional[str] = None
    ) -> Dict[str, Any]:
        """委托至 MCPAdminService。"""
        return await self._mcp.get_mcp_server_tools(server_name=server_name, user_api_key=user_api_key)

    async def create_mcp_server(self, config: MCPServerConfig, name: str) -> MCPServerConfig:
        """委托至 MCPAdminService。"""
        return await self._mcp.create_mcp_server(config=config, name=name)

    async def update_mcp_server(self, name: str, config: MCPServerConfig) -> MCPServerConfig:
        """委托至 MCPAdminService。"""
        return await self._mcp.update_mcp_server(name=name, config=config)

    async def delete_mcp_server(self, name: str) -> None:
        """委托至 MCPAdminService。"""
        return await self._mcp.delete_mcp_server(name=name)

    async def set_mcp_server_enabled(self, name: str, enabled: bool) -> MCPServerConfig:
        """委托至 MCPAdminService。"""
        return await self._mcp.set_mcp_server_enabled(name=name, enabled=enabled)

    async def list_a2a_servers(self) -> List[AdminA2AServerItem]:
        """委托至 A2AAdminService。"""
        return await self._a2a.list_a2a_servers()

    async def create_a2a_server(self, config: A2AServerConfig) -> A2AServerConfig:
        """委托至 A2AAdminService。"""
        return await self._a2a.create_a2a_server(config=config)

    async def update_a2a_server(
        self, server_id: str, config: A2AServerConfig, auth_provided: bool = True,
    ) -> A2AServerConfig:
        """委托至 A2AAdminService。"""
        return await self._a2a.update_a2a_server(server_id=server_id, config=config, auth_provided=auth_provided)

    async def delete_a2a_server(self, server_id: str) -> None:
        """委托至 A2AAdminService。"""
        return await self._a2a.delete_a2a_server(server_id=server_id)

    async def set_a2a_server_enabled(self, server_id: str, enabled: bool) -> A2AServerConfig:
        """委托至 A2AAdminService。"""
        return await self._a2a.set_a2a_server_enabled(server_id=server_id, enabled=enabled)

    async def get_user_mcp_permissions(self, user_id: str) -> Dict[str, object]:
        """委托至 PermissionAdminService。"""
        return await self._permissions.get_user_mcp_permissions(user_id=user_id)

    async def set_user_mcp_permissions(
        self,
        user_id: str,
        mcp_server_names: List[str],
        api_keys: Optional[Dict[str, str]] = None,
        keys_only: bool = False,
    ) -> None:
        """委托至 PermissionAdminService。"""
        return await self._permissions.set_user_mcp_permissions(user_id=user_id, mcp_server_names=mcp_server_names, api_keys=api_keys, keys_only=keys_only)

    async def get_user_a2a_permissions(self, user_id: str) -> List[str]:
        """委托至 PermissionAdminService。"""
        return await self._permissions.get_user_a2a_permissions(user_id=user_id)

    async def set_user_a2a_permissions(self, user_id: str, a2a_server_ids: List[str]) -> None:
        """委托至 PermissionAdminService。"""
        return await self._permissions.set_user_a2a_permissions(user_id=user_id, a2a_server_ids=a2a_server_ids)

    async def build_user_mcp_config(self, user: User) -> MCPConfig:
        """委托至 PermissionAdminService。"""
        return await self._permissions.build_user_mcp_config(user=user)

    async def build_user_a2a_config(self, user: User) -> A2AConfig:
        """委托至 PermissionAdminService。"""
        return await self._permissions.build_user_a2a_config(user=user)

    async def list_user_service_usage(
            self,
            kind: str,
            page: int = 1,
            page_size: int = 20,
            search: Optional[str] = None,
            owner_user_id: Optional[str] = None,
    ) -> Tuple[List[UserServiceUsageItem], PaginationMeta]:
        """委托至 UsageAdminService。"""
        return await self._usage.list_user_service_usage(kind=kind, page=page, page_size=page_size, search=search, owner_user_id=owner_user_id)

    async def set_user_mcp_server_enabled(
            self, server_name: str, enabled: bool, operator_id: Optional[str] = None,
    ) -> AdminUserServiceEnabledResponse:
        """委托至 UsageAdminService。"""
        return await self._usage.set_user_mcp_server_enabled(server_name=server_name, enabled=enabled, operator_id=operator_id)

    async def set_user_a2a_server_enabled(
            self, server_id: str, enabled: bool, operator_id: Optional[str] = None,
    ) -> AdminUserServiceEnabledResponse:
        """委托至 UsageAdminService。"""
        return await self._usage.set_user_a2a_server_enabled(server_id=server_id, enabled=enabled, operator_id=operator_id)

    # ==================== 组织 / 角色 / 权限 / 计划 ====================

    async def list_organizations(
            self, page: int = 1, page_size: int = 20,
            search: Optional[str] = None, status: Optional[str] = None,
    ) -> Tuple[List[AdminOrganizationItem], PaginationMeta]:
        """委托至 OrganizationAdminService。"""
        return await self._organizations.list_organizations(
            page=page, page_size=page_size, search=search, status=status,
        )

    async def create_organization(
            self, slug: str, name: str, description: str = "",
            owner_user_id: str = "", plan_key: Optional[str] = None,
            operator_id: Optional[str] = None,
    ) -> AdminOrganizationItem:
        """委托至 OrganizationAdminService。"""
        return await self._organizations.create_organization(
            slug=slug, name=name, description=description,
            owner_user_id=owner_user_id, plan_key=plan_key, operator_id=operator_id,
        )

    async def update_organization(
            self, org_id: str, name: Optional[str] = None,
            description: Optional[str] = None, status: Optional[str] = None,
            owner_user_id: Optional[str] = None,
            slug: Optional[str] = None,
            operator: Optional[User] = None,
    ) -> AdminOrganizationItem:
        """委托至 OrganizationAdminService。"""
        return await self._organizations.update_organization(
            org_id=org_id, name=name, description=description,
            status=status, owner_user_id=owner_user_id, slug=slug, operator=operator,
        )

    async def delete_organization(
            self, org_id: str, operator: User,
    ) -> None:
        """委托至 OrganizationAdminService。"""
        return await self._organizations.delete_organization(org_id=org_id, operator=operator)

    async def list_organization_members(
            self, org_id: str, operator: Optional[User] = None,
    ) -> List[AdminOrgMemberItem]:
        """委托至 OrganizationAdminService。"""
        return await self._organizations.list_members(org_id=org_id, operator=operator)

    async def add_organization_member(
            self, org_id: str, user_id: str, role_ids: List[str],
            operator_id: Optional[str] = None,
            operator: Optional[User] = None,
    ) -> AdminOrgMemberItem:
        """委托至 OrganizationAdminService。"""
        return await self._organizations.add_member(
            org_id=org_id, user_id=user_id, role_ids=role_ids,
            operator_id=operator_id, operator=operator,
        )

    async def remove_organization_member(
            self, org_id: str, user_id: str,
            operator: Optional[User] = None,
    ) -> None:
        """委托至 OrganizationAdminService。"""
        return await self._organizations.remove_member(
            org_id=org_id, user_id=user_id, operator=operator,
        )

    async def get_organization(
            self, org_id: str, operator: User,
    ) -> AdminOrganizationItem:
        """委托至 OrganizationAdminService。"""
        return await self._organizations.get_organization(org_id=org_id, operator=operator)

    async def update_organization_member_roles(
            self, org_id: str, user_id: str, role_ids: List[str], operator: User,
    ) -> AdminOrgMemberItem:
        """委托至 OrganizationAdminService。"""
        return await self._organizations.update_member_roles(
            org_id=org_id, user_id=user_id, role_ids=role_ids, operator=operator,
        )

    async def search_organization_candidates(
            self, org_id: str, operator: User,
            search: Optional[str] = None, exact: Optional[str] = None,
            page: int = 1, page_size: int = 20,
    ) -> Tuple[List[AdminOrgUserCandidate], PaginationMeta]:
        """委托至 OrganizationAdminService。"""
        return await self._organizations.search_candidates(
            org_id=org_id, operator=operator,
            search=search, exact=exact, page=page, page_size=page_size,
        )

    async def assign_organization_subscription(
            self, org_id: str, plan_key: str,
            current_period_end: Optional[str] = None,
            operator_id: Optional[str] = None,
    ) -> AdminSubscriptionItem:
        """委托至 OrganizationAdminService。"""
        return await self._organizations.assign_subscription(
            org_id=org_id, plan_key=plan_key,
            current_period_end=current_period_end, operator_id=operator_id,
        )

    async def list_permissions(self) -> AdminPermissionListResponse:
        """委托至 AccessAdminService。"""
        return await self._access.list_permissions()

    async def list_organization_role_permissions(self) -> AdminPermissionListResponse:
        """委托至 AccessAdminService。"""
        return await self._access.list_organization_role_permissions()

    async def list_organization_permissions(
            self, org_id: str, operator: User,
    ) -> AdminPermissionListResponse:
        """委托至 AccessAdminService。"""
        return await self._access.list_organization_permissions(
            org_id=org_id, operator=operator,
        )

    async def list_roles(
            self, org_id: Optional[str] = None, scope: str = "organization",
            operator: Optional[User] = None,
    ) -> List[AdminRoleItem]:
        """委托至 AccessAdminService。"""
        return await self._access.list_roles(org_id=org_id, scope=scope, operator=operator)

    async def create_role(
            self, org_id: Optional[str], key: str, name: str,
            description: str = "", permission_codes: Optional[List[str]] = None,
            operator: Optional[User] = None,
    ) -> AdminRoleItem:
        """委托至 AccessAdminService。"""
        return await self._access.create_role(
            org_id=org_id, key=key, name=name,
            description=description, permission_codes=permission_codes,
            operator=operator,
        )

    async def update_role(
            self, role_id: str, name: Optional[str] = None,
            description: Optional[str] = None,
            permission_codes: Optional[List[str]] = None,
            org_id: Optional[str] = None,
            operator: Optional[User] = None,
    ) -> AdminRoleItem:
        """委托至 AccessAdminService。"""
        return await self._access.update_role(
            role_id=role_id, name=name, description=description,
            permission_codes=permission_codes, org_id=org_id, operator=operator,
        )

    async def delete_role(
            self, role_id: str, org_id: Optional[str] = None,
            operator: Optional[User] = None,
    ) -> None:
        """委托至 AccessAdminService。"""
        return await self._access.delete_role(
            role_id=role_id, org_id=org_id, operator=operator,
        )

    async def set_user_roles(
            self, user_id: str, org_id: Optional[str],
            role_ids: List[str], operator_id: Optional[str] = None,
            operator: Optional[User] = None,
    ) -> AdminEffectiveAccessResponse:
        """委托至 AccessAdminService。"""
        return await self._access.set_user_roles(
            user_id=user_id, org_id=org_id, role_ids=role_ids,
            operator_id=operator_id, operator=operator,
        )

    async def get_user_effective_access(
            self, user_id: str, org_id: Optional[str] = None,
    ) -> AdminEffectiveAccessResponse:
        """委托至 AccessAdminService。"""
        return await self._access.get_effective_access(user_id=user_id, org_id=org_id)

    async def list_plans(self) -> List[AdminPlanItem]:
        """委托至 SubscriptionAdminService。"""
        return await self._plans.list_plans()

    async def create_plan(
            self, name: str, scope: str,
            description: str = "", rank: int = 0,
            is_public: bool = True, is_default: bool = False,
            entitlements: Optional[Dict[str, Any]] = None,
    ) -> AdminPlanItem:
        """委托至 SubscriptionAdminService。"""
        return await self._plans.create_plan(
            name=name, scope=scope, description=description,
            rank=rank, is_public=is_public, is_default=is_default,
            entitlements=entitlements,
        )

    async def update_plan(
            self, plan_key: str, name: Optional[str] = None,
            description: Optional[str] = None, rank: Optional[int] = None,
            is_public: Optional[bool] = None,
            entitlements: Optional[Dict[str, Any]] = None,
            scope: Optional[str] = None, status: Optional[str] = None,
    ) -> AdminPlanItem:
        """委托至 SubscriptionAdminService。"""
        return await self._plans.update_plan(
            plan_key=plan_key, name=name, description=description,
            rank=rank, is_public=is_public, entitlements=entitlements,
            scope=scope, status=status,
        )

    async def delete_plan(self, plan_key: str) -> None:
        """委托至 SubscriptionAdminService。"""
        await self._plans.delete_plan(plan_key)

    async def grant_credits(
            self, owner_type: str, owner_id: str, amount: float,
            reason: str = "", plan_key: Optional[str] = None,
            period_start: Optional[str] = None, period_end: Optional[str] = None,
            source_ref: Optional[str] = None,
    ) -> Any:
        """委托至 SubscriptionAdminService。"""
        return await self._plans.grant_credits(
            owner_type=owner_type, owner_id=owner_id, amount=amount,
            reason=reason, plan_key=plan_key, period_start=period_start,
            period_end=period_end, source_ref=source_ref,
        )

    async def adjust_credits(
            self, owner_type: str, owner_id: str, amount: float,
            reason: str = "", source_ref: Optional[str] = None,
    ) -> Any:
        """委托至 SubscriptionAdminService。"""
        return await self._plans.adjust_credits(
            owner_type=owner_type, owner_id=owner_id, amount=amount,
            reason=reason, source_ref=source_ref,
        )

    async def list_plan_credits(
            self, plan_key: str, owner_type: str, owner_id: str,
    ) -> Any:
        """委托至 SubscriptionAdminService。"""
        return await self._plans.list_credits(plan_key, owner_type, owner_id)

    async def get_credit_pricing(self) -> Dict[str, Any]:
        """委托至 SubscriptionAdminService。"""
        return await self._plans.get_credit_pricing()

    async def update_credit_pricing(
            self, raw: Dict[str, Any], operator_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """委托至 SubscriptionAdminService。"""
        return await self._plans.update_credit_pricing(raw, operator_id=operator_id)

    async def get_credit_usage(
            self, owner_type: str, owner_id: str,
            page: int = 1, page_size: int = 20,
    ) -> Dict[str, Any]:
        """委托至 SubscriptionAdminService。"""
        return await self._plans.get_credit_usage(
            owner_type, owner_id, page=page, page_size=page_size,
        )

    async def assign_user_subscription(
            self, user_id: str, plan_key: str,
            current_period_end: Optional[str] = None,
            operator_id: Optional[str] = None,
    ) -> AdminSubscriptionItem:
        """委托至 SubscriptionAdminService。"""
        return await self._plans.assign_user_subscription(
            user_id=user_id, plan_key=plan_key,
            current_period_end=current_period_end, operator_id=operator_id,
        )

    async def cancel_user_subscription(
            self, user_id: str, operator: Optional[User] = None,
    ) -> AdminCancelSubscriptionResult:
        """委托至 SubscriptionAdminService。"""
        return await self._plans.cancel_user_subscription(
            user_id=user_id, operator=operator,
        )
