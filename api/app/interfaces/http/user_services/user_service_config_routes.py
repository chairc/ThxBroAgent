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

"""用户自建MCP/A2A服务配置路由(普通用户自助入口, 非admin域)

权限模型:
- 任意登录用户可访问, 但仅能操作 owner_user_id == 当前用户 的配置;
- 系统/平台全局配置对该路由完全不可见(直接访问返回403);
- 凭证仅回显脱敏值, 写操作记录审计日志(不含凭证明文)。
"""
from typing import Optional, Dict

from fastapi import APIRouter, Body, Depends

from app.application.user_services.service import UserServiceConfigService
from app.domain.identity.models.user import User
from app.interfaces.schemas.base import Response
from app.interfaces.schemas.user_services.user_service_config import (
    CreateUserA2AServerRequest,
    CreateUserMCPServerRequest,
    UpdateUserA2AServerRequest,
    UpdateUserMCPServerRequest,
    UserA2AServerItem,
    UserA2AServerListResponse,
    UserMCPServerItem,
    UserMCPServerListResponse,
)
from app.bootstrap.wiring.user_services import get_user_service_config_service
from app.interfaces.http.dependencies import get_current_user

router = APIRouter(prefix="/user-services", tags=["用户服务配置"])


# ==================== MCP ====================

@router.get(
    path="/mcp-servers",
    response_model=Response[UserMCPServerListResponse],
    summary="获取我的MCP服务列表",
    description="仅返回当前用户自建的MCP服务(全局配置不可见),凭证字段已脱敏",
)
async def list_my_mcp_servers(
        service: UserServiceConfigService = Depends(get_user_service_config_service),
        current_user: User = Depends(get_current_user),
) -> Response[UserMCPServerListResponse]:
    """列出我的 MCP 服务端

    Args:
        service: 服务对象
        current_user: 当前用户
    """
    servers = await service.list_mcp_servers(current_user.id)
    return Response.success(
        msg="获取我的MCP服务列表成功",
        data=UserMCPServerListResponse(mcp_servers=servers),
    )


@router.post(
    path="/mcp-servers",
    response_model=Response[UserMCPServerItem],
    summary="新增我的MCP服务",
    description="新增用户自建MCP服务(受数量配额/鉴权类型/传输方式限制)",
)
async def create_my_mcp_server(
        request: CreateUserMCPServerRequest,
        service: UserServiceConfigService = Depends(get_user_service_config_service),
        current_user: User = Depends(get_current_user),
) -> Response[UserMCPServerItem]:
    """创建我的 MCP 服务端

    Args:
        request: 请求对象
        service: 服务对象
        current_user: 当前用户
    """
    server = await service.create_mcp_server(current_user.id, request)
    return Response.success(msg="新增MCP服务成功", data=server)


@router.put(
    path="/mcp-servers/{server_name}",
    response_model=Response[UserMCPServerItem],
    summary="更新我的MCP服务",
    description="更新当前用户自建MCP服务(非本人配置返回403)",
)
async def update_my_mcp_server(
        server_name: str,
        request: UpdateUserMCPServerRequest,
        service: UserServiceConfigService = Depends(get_user_service_config_service),
        current_user: User = Depends(get_current_user),
) -> Response[UserMCPServerItem]:
    """更新我的 MCP 服务端

    Args:
        server_name: 服务端名称
        request: 请求对象
        service: 服务对象
        current_user: 当前用户
    """
    server = await service.update_mcp_server(current_user.id, server_name, request)
    return Response.success(msg="更新MCP服务成功", data=server)


@router.put(
    path="/mcp-servers/{server_name}/enabled",
    response_model=Response[UserMCPServerItem],
    summary="启用/禁用我的MCP服务",
    description="启用或禁用当前用户自建MCP服务(非本人配置返回403)",
)
async def set_my_mcp_server_enabled(
        server_name: str,
        enabled: bool = Body(..., embed=True, description="是否启用"),
        service: UserServiceConfigService = Depends(get_user_service_config_service),
        current_user: User = Depends(get_current_user),
) -> Response[UserMCPServerItem]:
    """设置我的 MCP 服务端启用状态

    Args:
        server_name: 服务端名称
        enabled: 是否启用
        service: 服务对象
        current_user: 当前用户
    """
    server = await service.set_mcp_server_enabled(current_user.id, server_name, enabled)
    return Response.success(msg="更新MCP服务状态成功", data=server)


@router.delete(
    path="/mcp-servers/{server_name}",
    response_model=Response[Optional[Dict]],
    summary="删除我的MCP服务",
    description="删除当前用户自建MCP服务(非本人配置返回403)",
)
async def delete_my_mcp_server(
        server_name: str,
        service: UserServiceConfigService = Depends(get_user_service_config_service),
        current_user: User = Depends(get_current_user),
) -> Response[Optional[Dict]]:
    """删除我的 MCP 服务端

    Args:
        server_name: 服务端名称
        service: 服务对象
        current_user: 当前用户
    """
    await service.delete_mcp_server(current_user.id, server_name)
    return Response.success(msg="删除MCP服务成功")


# ==================== A2A ====================

@router.get(
    path="/a2a-servers",
    response_model=Response[UserA2AServerListResponse],
    summary="获取我的A2A服务列表",
    description="仅返回当前用户自建的A2A服务(全局配置不可见),凭证字段已脱敏",
)
async def list_my_a2a_servers(
        service: UserServiceConfigService = Depends(get_user_service_config_service),
        current_user: User = Depends(get_current_user),
) -> Response[UserA2AServerListResponse]:
    """列出我的 A2A 服务端

    Args:
        service: 服务对象
        current_user: 当前用户
    """
    servers = await service.list_a2a_servers(current_user.id)
    return Response.success(
        msg="获取我的A2A服务列表成功",
        data=UserA2AServerListResponse(a2a_servers=servers),
    )


@router.post(
    path="/a2a-servers",
    response_model=Response[UserA2AServerItem],
    summary="新增我的A2A服务",
    description="新增用户自建A2A服务(必须配置非none鉴权,受数量配额限制)",
)
async def create_my_a2a_server(
        request: CreateUserA2AServerRequest,
        service: UserServiceConfigService = Depends(get_user_service_config_service),
        current_user: User = Depends(get_current_user),
) -> Response[UserA2AServerItem]:
    """创建我的 A2A 服务端

    Args:
        request: 请求对象
        service: 服务对象
        current_user: 当前用户
    """
    server = await service.create_a2a_server(current_user.id, request)
    return Response.success(msg="新增A2A服务成功", data=server)


@router.put(
    path="/a2a-servers/{server_id}",
    response_model=Response[UserA2AServerItem],
    summary="更新我的A2A服务",
    description="更新当前用户自建A2A服务(非本人配置返回403,鉴权不得降级为none)",
)
async def update_my_a2a_server(
        server_id: str,
        request: UpdateUserA2AServerRequest,
        service: UserServiceConfigService = Depends(get_user_service_config_service),
        current_user: User = Depends(get_current_user),
) -> Response[UserA2AServerItem]:
    """更新我的 A2A 服务端

    Args:
        server_id: 服务端 ID
        request: 请求对象
        service: 服务对象
        current_user: 当前用户
    """
    server = await service.update_a2a_server(current_user.id, server_id, request)
    return Response.success(msg="更新A2A服务成功", data=server)


@router.put(
    path="/a2a-servers/{server_id}/enabled",
    response_model=Response[UserA2AServerItem],
    summary="启用/禁用我的A2A服务",
    description="启用或禁用当前用户自建A2A服务(非本人配置返回403)",
)
async def set_my_a2a_server_enabled(
        server_id: str,
        enabled: bool = Body(..., embed=True, description="是否启用"),
        service: UserServiceConfigService = Depends(get_user_service_config_service),
        current_user: User = Depends(get_current_user),
) -> Response[UserA2AServerItem]:
    """设置我的 A2A 服务端启用状态

    Args:
        server_id: 服务端 ID
        enabled: 是否启用
        service: 服务对象
        current_user: 当前用户
    """
    server = await service.set_a2a_server_enabled(current_user.id, server_id, enabled)
    return Response.success(msg="更新A2A服务状态成功", data=server)


@router.delete(
    path="/a2a-servers/{server_id}",
    response_model=Response[Optional[Dict]],
    summary="删除我的A2A服务",
    description="删除当前用户自建A2A服务(非本人配置返回403)",
)
async def delete_my_a2a_server(
        server_id: str,
        service: UserServiceConfigService = Depends(get_user_service_config_service),
        current_user: User = Depends(get_current_user),
) -> Response[Optional[Dict]]:
    """删除我的 A2A 服务端

    Args:
        server_id: 服务端 ID
        service: 服务对象
        current_user: 当前用户
    """
    await service.delete_a2a_server(current_user.id, server_id)
    return Response.success(msg="删除A2A服务成功")