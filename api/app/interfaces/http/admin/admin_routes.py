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

"""系统管理路由 - 用户管理/MCP&A2A配置管理/权限分配

权限分级（由 `authz.policy` 路由策略统一判定）:
- 超管专属路由（`SUPER_ADMIN_ONLY_ROUTES`）：Bot / 用户服务所有权转移、
  用户 A2A 授权、待注销账户处置、平台角色授予等不可委派能力。
- 管理端路由：用户管理按 `admin.users.read/write`；MCP / A2A 服务配置按
  `admin.mcp.*` / `admin.a2a.*`；工具包按 `admin.tools.read`；服务使用情况按
  `admin.server.overview.read`（启停按服务类型走 MCP / A2A 写码）；资产总览 /
  孤儿资产按 `admin.asset.overview.read` / `admin.asset.orphans.*`。
- MCP 用户授权对平台管理员只允许维护个人密钥（授权勾选保持现状）。

本模块为路由聚合门面：按资源拆分到同目录路由模块，保持 route path/method、
响应契约、依赖注入、权限守卫与旧导入路径不变。
"""
from fastapi import APIRouter

from app.interfaces.http.admin import (
    admin_a2a_routes,
    admin_asset_routes,
    admin_mcp_routes,
    admin_permission_routes,
    admin_tooling_routes,
    admin_user_routes,
)
from app.interfaces.http.admin.admin_a2a_routes import (
    create_a2a_server,
    delete_a2a_server,
    list_a2a_servers,
    set_a2a_server_enabled,
    update_a2a_server,
)
from app.interfaces.http.admin.admin_asset_routes import (
    archive_orphan_skills,
    get_asset_overview,
    list_orphan_assets,
    list_user_service_usage,
    set_user_a2a_server_enabled,
    set_user_mcp_server_enabled,
    transfer_bot,
    transfer_user_a2a_server,
    transfer_user_mcp_server,
)
from app.interfaces.http.admin.admin_mcp_routes import (
    create_mcp_server,
    delete_mcp_server,
    get_mcp_server_tools,
    get_mcp_servers_health,
    list_mcp_servers,
    set_mcp_server_enabled,
    update_mcp_server,
)
from app.interfaces.http.admin.admin_permission_routes import (
    get_user_a2a_permissions,
    get_user_mcp_permissions,
    set_user_a2a_permissions,
    set_user_mcp_permissions,
)
from app.interfaces.http.admin.admin_tooling_routes import (
    get_tool_loading_status,
    list_tool_packs,
)
from app.interfaces.http.admin.admin_user_routes import (
    create_user,
    delete_user,
    get_user_asset_impact,
    list_user_sessions,
    list_users,
    set_user_password,
    update_user_profile,
    update_user_role,
    update_user_status,
)

__all__ = [
    "router",
    "create_user",
    "list_users",
    "update_user_role",
    "update_user_status",
    "update_user_profile",
    "set_user_password",
    "get_user_asset_impact",
    "delete_user",
    "list_user_sessions",
    "list_mcp_servers",
    "get_mcp_servers_health",
    "get_mcp_server_tools",
    "create_mcp_server",
    "update_mcp_server",
    "delete_mcp_server",
    "set_mcp_server_enabled",
    "list_a2a_servers",
    "create_a2a_server",
    "update_a2a_server",
    "delete_a2a_server",
    "set_a2a_server_enabled",
    "get_user_mcp_permissions",
    "set_user_mcp_permissions",
    "get_user_a2a_permissions",
    "set_user_a2a_permissions",
    "list_tool_packs",
    "get_tool_loading_status",
    "list_user_service_usage",
    "set_user_mcp_server_enabled",
    "set_user_a2a_server_enabled",
    "transfer_bot",
    "transfer_user_mcp_server",
    "transfer_user_a2a_server",
    "get_asset_overview",
    "list_orphan_assets",
    "archive_orphan_skills",
]

# 保持与原单文件一致的注册顺序：用户 → MCP → A2A → 权限 → 工具包 → 资产
router = APIRouter()
router.include_router(admin_user_routes.router)
router.include_router(admin_mcp_routes.router)
router.include_router(admin_a2a_routes.router)
router.include_router(admin_permission_routes.router)
router.include_router(admin_tooling_routes.router)
router.include_router(admin_asset_routes.router)
