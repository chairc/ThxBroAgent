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

"""管理端 A2A 服务配置路由。

路由前缀: /admin, tags=["系统管理"]；更新时鉴权字段未随请求提交则保持库中原值；
管理面权限按 `admin.a2a.*` 判定。
"""
from typing import Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from app.application.admin.models import PaginationMeta
from app.application.admin.service import AdminService
from app.bootstrap.wiring.admin import get_admin_service
from app.core.i18n import localized
from app.domain.app_config.models.app_config import (
    A2AAuthScheme,
    A2AServerConfig,
)
from app.interfaces.schemas.admin.admin import (
    AdminA2AServerListResponse,
    CreateA2AServerRequest,
    UpdateA2AServerRequest,
    UpdateEnabledRequest,
)
from app.interfaces.schemas.base import Response

router = APIRouter(prefix="/admin", tags=["系统管理"])


def _parse_a2a_auth_scheme(value: Optional[str]) -> A2AAuthScheme:
    """解析A2A鉴权策略字符串(非法值返回400,避免静默落none)"""
    try:
        return A2AAuthScheme(value or A2AAuthScheme.NONE.value)
    except ValueError:
        allowed = "/".join(scheme.value for scheme in A2AAuthScheme)
        raise HTTPException(
            status_code=400,
            detail=localized("Unsupported A2A auth policy [{value}], allowed values: {allowed}", value=value, allowed=allowed),
        )


# ==================== A2A配置管理 ====================

@router.get(
    path="/a2a-servers",
    response_model=Response[AdminA2AServerListResponse],
    summary="获取A2A服务列表",
    description="获取A2A服务列表(含分类、平台名、授权用户数)",
)
async def list_a2a_servers(
        page: Optional[int] = Query(default=None, ge=1, description="页码(从1开始,不传则不分页)"),
        page_size: Optional[int] = Query(default=None, ge=1, le=100, description="每页数量(1-100)"),
        search: Optional[str] = Query(default=None, description="按服务ID/名称/描述/URL/平台名搜索"),
        admin_service: AdminService = Depends(get_admin_service),
) -> Response[AdminA2AServerListResponse]:
    """列出 A2A 服务

    Args:
        page: 页码（不传则返回全量，保持兼容）
        page_size: 每页数量
        search: 搜索关键字
        admin_service: 管理端应用服务（依赖注入）
    """
    servers = await admin_service.list_a2a_servers()
    if search and search.strip():
        query = search.strip().lower()
        servers = [
            server for server in servers
            if query in server.id.lower()
            or query in (server.name or "").lower()
            or query in (server.description or "").lower()
            or query in (server.base_url or "").lower()
            or query in (server.platform_name or "").lower()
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
        msg="获取A2A服务列表成功",
        data=AdminA2AServerListResponse(a2a_servers=servers, pagination=pagination),
    )


@router.post(
    path="/a2a-servers",
    response_model=Response[Optional[Dict]],
    summary="新增A2A服务配置",
    description="新增A2A服务配置,需要超级管理员权限",
)
async def create_a2a_server(
        request: CreateA2AServerRequest,
        admin_service: AdminService = Depends(get_admin_service),
) -> Response[Optional[Dict]]:
    """新增 A2A 服务配置

    Args:
        request: 请求体
        admin_service: 管理端应用服务（依赖注入）
    """
    config = A2AServerConfig(
        base_url=request.base_url,
        enabled=request.enabled,
        category=request.category,
        platform_name=request.platform_name,
        auth_scheme=_parse_a2a_auth_scheme(request.auth_scheme),
        auth_token_header=request.auth_token_header,
        auth_config=request.auth_config or {},
    )
    await admin_service.create_a2a_server(config)
    return Response.success(msg="新增A2A服务配置成功")


@router.put(
    path="/a2a-servers/{a2a_id}",
    response_model=Response[Optional[Dict]],
    summary="更新A2A服务配置",
    description="更新A2A服务配置,需要超级管理员权限",
)
async def update_a2a_server(
        a2a_id: str,
        request: UpdateA2AServerRequest,
        admin_service: AdminService = Depends(get_admin_service),
) -> Response[Optional[Dict]]:
    """更新 A2A 服务配置

    Args:
        a2a_id: A2A 服务 ID
    """
    config = A2AServerConfig(
        id=a2a_id,
        base_url=request.base_url or "",
        enabled=request.enabled if request.enabled is not None else True,
        category=request.category if request.category else "system",
        platform_name=request.platform_name,
        auth_scheme=_parse_a2a_auth_scheme(request.auth_scheme) if request.auth_scheme else A2AAuthScheme.NONE,
        auth_token_header=request.auth_token_header,
        auth_config=request.auth_config or {},
    )
    # 鉴权字段未随请求提交时保持库中原值,避免部分更新误清空凭证导致委派被拦截
    auth_provided = bool(
        {"auth_scheme", "auth_token_header", "auth_config"} & request.model_fields_set
    )
    await admin_service.update_a2a_server(a2a_id, config, auth_provided=auth_provided)
    return Response.success(msg="更新A2A服务配置成功")


@router.delete(
    path="/a2a-servers/{a2a_id}",
    response_model=Response[Optional[Dict]],
    summary="删除A2A服务配置",
    description="删除A2A服务配置,需要超级管理员权限",
)
async def delete_a2a_server(
        a2a_id: str,
        admin_service: AdminService = Depends(get_admin_service),
) -> Response[Optional[Dict]]:
    """删除 A2A 服务配置

    Args:
        a2a_id: A2A 服务 ID
    """
    await admin_service.delete_a2a_server(a2a_id)
    return Response.success(msg="删除A2A服务配置成功")


@router.put(
    path="/a2a-servers/{a2a_id}/enabled",
    response_model=Response[Optional[Dict]],
    summary="启用/禁用A2A服务",
    description="更新A2A服务的启用状态",
)
async def set_a2a_server_enabled(
        a2a_id: str,
        request: UpdateEnabledRequest,
        admin_service: AdminService = Depends(get_admin_service),
) -> Response[Optional[Dict]]:
    """启用或停用 A2A 服务

    Args:
        a2a_id: A2A 服务 ID
    """
    await admin_service.set_a2a_server_enabled(a2a_id, request.enabled)
    return Response.success(msg="更新A2A服务启用状态成功")
