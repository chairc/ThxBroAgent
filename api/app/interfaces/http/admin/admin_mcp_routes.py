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

"""管理端 MCP 服务配置路由。

路由前缀: /admin, tags=["系统管理"]；鉴权字段按分类派生（platform→user_api_key，
system→none），不暴露写接口；管理面权限按 `admin.mcp.*` 判定。
"""
import os
import socket
from typing import Dict, Optional

from fastapi import APIRouter, Depends, Query

from app.application.admin.models import PaginationMeta
from app.application.admin.service import AdminService
from app.bootstrap.wiring.admin import get_admin_service
from app.bootstrap.wiring.agents import _get_user_mcp_api_key
from app.domain.app_config.models.app_config import (
    MCPServerAuthScheme,
    MCPServerConfig,
    MCPTransport,
)
from app.domain.identity.models.user import User
from app.interfaces.http.dependencies import get_current_user
from app.interfaces.schemas.admin.admin import (
    AdminMCPServerHealthItem,
    AdminMCPServerHealthResponse,
    AdminMCPServerListResponse,
    CreateMCPServerRequest,
    UpdateEnabledRequest,
    UpdateMCPServerRequest,
)
from app.interfaces.schemas.base import Response

router = APIRouter(prefix="/admin", tags=["系统管理"])


# ==================== MCP配置管理 ====================

@router.get(
    path="/mcp-servers",
    response_model=Response[AdminMCPServerListResponse],
    summary="获取MCP服务列表",
    description="获取MCP服务基础配置列表(不含工具列表,工具通过/mcp-servers/{name}/tools懒加载)",
)
async def list_mcp_servers(
        page: Optional[int] = Query(default=None, ge=1, description="页码(从1开始,不传则不分页)"),
        page_size: Optional[int] = Query(default=None, ge=1, le=100, description="每页数量(1-100)"),
        search: Optional[str] = Query(default=None, description="按服务名/平台名/描述/分类搜索"),
        admin_service: AdminService = Depends(get_admin_service),
) -> Response[AdminMCPServerListResponse]:
    """列出 MCP 服务

    Args:
        page: 页码（不传则返回全量，保持兼容）
        page_size: 每页数量
        search: 搜索关键字
        admin_service: 管理端应用服务（依赖注入）
    """
    servers = await admin_service.list_mcp_servers()
    if search and search.strip():
        query = search.strip().lower()
        servers = [
            server for server in servers
            if query in server.server_name.lower()
            or query in (server.description or "").lower()
            or query in (server.platform_name or "").lower()
            or query in server.category.lower()
        ]
    pagination = None
    if page is not None or page_size is not None:
        current_page = page or 1
        size = page_size or 20
        total = len(servers)
        start = (current_page - 1) * size
        servers = servers[start:start + size]
        pagination = PaginationMeta(
            page=current_page,
            page_size=size,
            total=total,
            total_pages=max(1, (total + size - 1) // size),
        )
    return Response.success(
        msg="获取MCP服务列表成功",
        data=AdminMCPServerListResponse(mcp_servers=servers, pagination=pagination),
    )


@router.get(
    path="/mcp-servers/health",
    response_model=Response[AdminMCPServerHealthResponse],
    summary="获取MCP服务健康与延迟快照",
    description=(
        "per-server健康状态/成功率/延迟分位/最近失败原因(排障口径)。"
        "计数为本副本进程内口径(api多副本各自统计),跨副本聚合请用Prometheus指标"
        "mcp_invoke_total / mcp_invoke_duration_seconds / mcp_pool_health"
    ),
)
async def get_mcp_servers_health(
        admin_service: AdminService = Depends(get_admin_service),
) -> Response[AdminMCPServerHealthResponse]:
    """获取 MCP 服务健康状态列表

    Args:
        admin_service: 管理端应用服务（依赖注入）
    """
    from app.domain.agents.tools.mcp_runtime.registry import get_mcp_connection_registry

    servers = await admin_service.list_mcp_servers()
    snapshots = get_mcp_connection_registry().health_snapshot(
        [server.server_name for server in servers]
    )
    return Response.success(
        msg="获取MCP健康快照成功",
        data=AdminMCPServerHealthResponse(
            servers=[AdminMCPServerHealthItem(**item) for item in snapshots],
            replica=f"{socket.gethostname()}:{os.getpid()}",
        ),
    )


@router.get(
    path="/mcp-servers/{server_name}/tools",
    response_model=Response[Optional[Dict]],
    summary="获取MCP服务工具列表",
    description="懒加载: 连接指定MCP服务获取工具名列表(超时10s,user_api_key服务需当前管理员已配置个人密钥)",
)
async def get_mcp_server_tools(
        server_name: str,
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(get_current_user),
) -> Response[Optional[Dict]]:
    # 获取当前管理员的个人MCP密钥(供user_api_key策略服务探测鉴权)
    """探测并列出 MCP 服务可用工具

    Args:
        server_name: MCP 服务名
    """
    user_api_key = await _get_user_mcp_api_key(current_user.id, server_name)
    result = await admin_service.get_mcp_server_tools(server_name, user_api_key=user_api_key)
    return Response.success(msg="获取工具列表成功", data=result)


@router.post(
    path="/mcp-servers",
    response_model=Response[Optional[Dict]],
    summary="新增MCP服务配置",
    description="新增MCP服务配置(系统/平台),需要超级管理员权限",
)
async def create_mcp_server(
        request: CreateMCPServerRequest,
        admin_service: AdminService = Depends(get_admin_service),
) -> Response[Optional[Dict]]:
    # B模式标准: 鉴权字段不在管理面暴露,按分类派生——
    # platform(业务系统)→user_api_key(管理员在用户分配时配置个人密钥),
    # system(公共服务)→none(静态headers原样透传)
    """新增 MCP 服务配置

    Args:
        request: 请求体
        admin_service: 管理端应用服务（依赖注入）
    """
    is_platform = request.category == "platform"
    config = MCPServerConfig(
        transport=MCPTransport(request.transport),
        enabled=request.enabled,
        description=request.description,
        env=request.env,
        requires_auth=is_platform,
        auth_scheme=MCPServerAuthScheme.USER_API_KEY if is_platform else MCPServerAuthScheme.NONE,
        command=request.command,
        args=request.args,
        url=request.url,
        headers=request.headers,
        category=request.category,
        platform_name=request.platform_name,
        cacheable_tools=request.cacheable_tools,
        idempotent_tools=request.idempotent_tools,
        invoke_timeout=request.invoke_timeout,
        max_concurrency=request.max_concurrency,
    )
    await admin_service.create_mcp_server(config, request.server_name)
    return Response.success(msg="新增MCP服务配置成功")


@router.put(
    path="/mcp-servers/{server_name}",
    response_model=Response[Optional[Dict]],
    summary="更新MCP服务配置",
    description="更新MCP服务配置(含分类、平台名),需要超级管理员权限",
)
async def update_mcp_server(
        server_name: str,
        request: UpdateMCPServerRequest,
        admin_service: AdminService = Depends(get_admin_service),
) -> Response[Optional[Dict]]:
    # 先获取现有配置,再用请求中的非空字段覆盖(全量覆盖语义)
    # B模式标准: 鉴权字段按分类派生(同新增),编辑后与分类保持一致
    """更新 MCP 服务配置

    Args:
        server_name: MCP 服务名
    """
    effective_category = request.category if request.category else "system"
    is_platform = effective_category == "platform"
    config = MCPServerConfig(
        transport=MCPTransport(request.transport) if request.transport else MCPTransport.STREAMABLE_HTTP,
        enabled=request.enabled if request.enabled is not None else True,
        description=request.description,
        env=request.env,
        requires_auth=is_platform,
        auth_scheme=MCPServerAuthScheme.USER_API_KEY if is_platform else MCPServerAuthScheme.NONE,
        command=request.command,
        args=request.args,
        url=request.url,
        headers=request.headers,
        category=effective_category,
        platform_name=request.platform_name,
        cacheable_tools=request.cacheable_tools or [],
        idempotent_tools=request.idempotent_tools or [],
        invoke_timeout=request.invoke_timeout,
        max_concurrency=request.max_concurrency,
    )
    await admin_service.update_mcp_server(server_name, config)
    return Response.success(msg="更新MCP服务配置成功")


@router.delete(
    path="/mcp-servers/{server_name}",
    response_model=Response[Optional[Dict]],
    summary="删除MCP服务配置",
    description="删除MCP服务配置,需要超级管理员权限",
)
async def delete_mcp_server(
        server_name: str,
        admin_service: AdminService = Depends(get_admin_service),
) -> Response[Optional[Dict]]:
    """删除 MCP 服务配置

    Args:
        server_name: MCP 服务名
    """
    await admin_service.delete_mcp_server(server_name)
    return Response.success(msg="删除MCP服务配置成功")


@router.put(
    path="/mcp-servers/{server_name}/enabled",
    response_model=Response[Optional[Dict]],
    summary="启用/禁用MCP服务",
    description="更新MCP服务的启用状态",
)
async def set_mcp_server_enabled(
        server_name: str,
        request: UpdateEnabledRequest,
        admin_service: AdminService = Depends(get_admin_service),
) -> Response[Optional[Dict]]:
    """启用或停用 MCP 服务

    Args:
        server_name: MCP 服务名
    """
    await admin_service.set_mcp_server_enabled(server_name, request.enabled)
    return Response.success(msg="更新MCP服务启用状态成功")
