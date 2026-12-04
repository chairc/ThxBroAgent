#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""系统管理门面 - 按资源组合用户/资产/MCP/A2A/权限/用量子服务

三级角色体系:
- SUPER_ADMIN: 超级管理员(不可前台修改,拥有全部权限)
- ADMIN: 管理员(可管理用户和MCP/A2A配置)
- USER: 普通用户(仅可使用已授权的MCP/A2A)
"""
from app.application.admin.models import AdminA2AServerItem, AdminArchiveOrphanSkillsResponse, AdminAssetImpactResponse, AdminAssetOverviewResponse, AdminMCPServerItem, AdminOrphanAssetsResponse, AdminOwnershipTransferResponse, AdminUserItem, AdminUserServiceEnabledResponse, PaginationMeta, UserServiceUsageItem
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
        managed_mcp_server: Optional[str] = None,
    ) -> AdminUserItem:
        """委托至 UserAdminService。"""
        return await self._users.update_user_role(user_id=user_id, role=role, managed_mcp_server=managed_mcp_server)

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
    ) -> Dict[str, int]:
        """委托至 UserAdminService。"""
        return await self._users.delete_user(user_id=user_id, confirm_user_id=confirm_user_id, archive_assets=archive_assets, revoke_inbound=revoke_inbound, force_public=force_public, operator_id=operator_id)

    async def list_user_sessions(
        self, user_id: str, actor_scope: Optional[str] = None,
    ) -> List[Session]:
        """委托至 UserAdminService。"""
        return await self._users.list_user_sessions(user_id=user_id, actor_scope=actor_scope)

    async def get_user_asset_impact(self, user_id: str) -> AdminAssetImpactResponse:
        """委托至 AssetAdminService。"""
        return await self._assets.get_user_asset_impact(user_id=user_id)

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
        actor_scope: Optional[str] = None,
    ) -> None:
        """委托至 PermissionAdminService。"""
        return await self._permissions.set_user_mcp_permissions(user_id=user_id, mcp_server_names=mcp_server_names, api_keys=api_keys, actor_scope=actor_scope)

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
            owner_scope_mcp: Optional[str] = None,
    ) -> Tuple[List[UserServiceUsageItem], PaginationMeta]:
        """委托至 UsageAdminService。"""
        return await self._usage.list_user_service_usage(kind=kind, page=page, page_size=page_size, search=search, owner_user_id=owner_user_id, owner_scope_mcp=owner_scope_mcp)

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
