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

"""管理端用户 MCP/A2A 权限分配路由。

路由前缀: /admin, tags=["系统管理"]；平台管理员仅可维护已授权服务的个人密钥。
"""
from typing import Dict, Optional

from fastapi import APIRouter, Depends

from app.application.admin.service import AdminService
from app.domain.identity.models.user import User, UserRole
from app.interfaces.http.dependencies import get_current_user
from app.interfaces.schemas.admin.admin import (
    UpdateUserA2aPermissionsRequest,
    UpdateUserMcpPermissionsRequest,
    UserA2aPermissionsResponse,
    UserMcpPermissionsResponse,
)
from app.interfaces.schemas.base import Response
from app.bootstrap.wiring.admin import get_admin_service

router = APIRouter(prefix="/admin", tags=["系统管理"])


# ==================== 权限管理 ====================

@router.get(
    path="/users/{user_id}/mcp-permissions",
    response_model=Response[UserMcpPermissionsResponse],
    summary="获取用户MCP权限列表",
    description="获取用户已授权的平台MCP服务名列表与个人密钥配置状态",
)
async def get_user_mcp_permissions(
        user_id: str,
        admin_service: AdminService = Depends(get_admin_service),
) -> Response[UserMcpPermissionsResponse]:
    """查询用户的 MCP 服务权限

    Args:
        user_id: 用户 ID
    """
    permissions = await admin_service.get_user_mcp_permissions(user_id)
    return Response.success(
        msg="获取用户MCP权限列表成功",
        data=UserMcpPermissionsResponse(
            user_id=user_id,
            mcp_server_names=permissions["mcp_server_names"],
            api_keys_configured=permissions["api_keys_configured"],
        ),
    )


@router.put(
    path="/users/{user_id}/mcp-permissions",
    response_model=Response[Optional[Dict]],
    summary="设置用户MCP权限",
    description="批量设置用户平台MCP权限(全量覆盖),可同时增量更新各服务个人密钥(非空=设置,空串=清除);"
                "平台管理员仅可更新用户已授权服务的个人密钥(授权勾选保持现状)",
)
async def set_user_mcp_permissions(
        user_id: str,
        request: UpdateUserMcpPermissionsRequest,
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(get_current_user),
) -> Response[Optional[Dict]]:
    """更新用户的 MCP 服务权限

    Args:
        user_id: 用户 ID
    """
    keys_only = current_user.role != UserRole.SUPER_ADMIN
    await admin_service.set_user_mcp_permissions(
        user_id, request.mcp_server_names,
        api_keys=request.api_keys, keys_only=keys_only,
    )
    return Response.success(msg="设置用户MCP权限成功")


@router.get(
    path="/users/{user_id}/a2a-permissions",
    response_model=Response[UserA2aPermissionsResponse],
    summary="获取用户A2A权限列表",
    description="获取用户已授权的平台A2A服务ID列表,仅超级管理员可操作",
)
async def get_user_a2a_permissions(
        user_id: str,
        admin_service: AdminService = Depends(get_admin_service),
) -> Response[UserA2aPermissionsResponse]:
    """查询用户的 A2A 服务权限

    Args:
        user_id: 用户 ID
    """
    permissions = await admin_service.get_user_a2a_permissions(user_id)
    return Response.success(
        msg="获取用户A2A权限列表成功",
        data=UserA2aPermissionsResponse(user_id=user_id, a2a_server_ids=permissions),
    )


@router.put(
    path="/users/{user_id}/a2a-permissions",
    response_model=Response[Optional[Dict]],
    summary="设置用户A2A权限",
    description="批量设置用户平台A2A权限(全量覆盖),仅超级管理员可操作",
)
async def set_user_a2a_permissions(
        user_id: str,
        request: UpdateUserA2aPermissionsRequest,
        admin_service: AdminService = Depends(get_admin_service),
) -> Response[Optional[Dict]]:
    """更新用户的 A2A 服务权限

    Args:
        user_id: 用户 ID
    """
    await admin_service.set_user_a2a_permissions(user_id, request.a2a_server_ids)
    return Response.success(msg="设置用户A2A权限成功")
