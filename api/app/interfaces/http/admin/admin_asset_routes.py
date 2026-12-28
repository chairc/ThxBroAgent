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

"""管理端用户服务使用情况、所有权转移与资产治理路由。

路由前缀: /admin, tags=["系统管理"]；服务用量按 `admin.server.overview.read`，
启停按服务类型走 MCP/A2A 写码；所有权转移与资产总览/孤儿资产为超管专属。
"""
from typing import Optional

from fastapi import APIRouter, Depends, Query

from app.application.admin.service import AdminService
from app.bootstrap.wiring.admin import get_admin_service
from app.domain.identity.models.user import User
from app.interfaces.http.dependencies import get_current_user
from app.interfaces.schemas.admin.admin import (
    AdminArchiveOrphanSkillsResponse,
    AdminAssetOverviewResponse,
    AdminOrphanAssetsResponse,
    AdminOwnershipTransferRequest,
    AdminOwnershipTransferResponse,
    AdminUserServiceEnabledResponse,
    UpdateEnabledRequest,
    UserServiceUsageResponse,
)
from app.interfaces.schemas.base import Response

router = APIRouter(prefix="/admin", tags=["系统管理"])


# ==================== 用户自建服务使用情况 ====================

@router.get(
    path="/user-services/usage",
    response_model=Response[UserServiceUsageResponse],
    summary="用户服务使用情况",
    description=(
        "分页查看用户自建MCP/A2A服务(谁配置了哪些服务、启用状态、最近调用与失败)。"
        "MCP调用指标为本副本口径。"
    ),
)
async def list_user_service_usage(
        kind: str = Query(default="mcp", description="服务类型(mcp/a2a)"),
        page: int = Query(default=1, ge=1, description="页码(从1开始)"),
        page_size: int = Query(default=20, ge=1, le=100, description="每页数量(1-100)"),
        search: Optional[str] = Query(default=None, description="按服务标识/用户名/显示名/手机号模糊搜索"),
        owner_user_id: Optional[str] = Query(default=None, description="按所有者用户ID精确过滤"),
        admin_service: AdminService = Depends(get_admin_service),
) -> Response[UserServiceUsageResponse]:
    """分页查询用户服务用量

    Args:
        kind: 服务类型
        page: 页码
        page_size: 每页数量
        search: 模糊搜索
        owner_user_id: 按归属用户筛选
    """
    items, pagination = await admin_service.list_user_service_usage(
        kind=kind,
        page=page,
        page_size=page_size,
        search=search,
        owner_user_id=owner_user_id,
    )
    return Response.success(
        msg="获取用户服务使用情况成功",
        data=UserServiceUsageResponse(kind=kind, items=items, pagination=pagination),
    )


@router.post(
    path="/user-services/mcp-servers/{server_id}/enabled",
    response_model=Response[AdminUserServiceEnabledResponse],
    summary="启停用户自建MCP服务",
    description="管理员启用/禁用用户自建MCP服务(仅owner_user_id非空);"
                "平台服务请使用原管理接口;响应不包含任何凭证字段",
)
async def set_user_mcp_server_enabled(
        server_id: str,
        request: UpdateEnabledRequest,
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(get_current_user),
) -> Response[AdminUserServiceEnabledResponse]:
    """启用或停用用户自建 MCP 服务

    Args:
        server_id: 用户自建服务 ID
    """
    result = await admin_service.set_user_mcp_server_enabled(
        server_id, request.enabled, operator_id=current_user.id,
    )
    return Response.success(msg="更新MCP服务启停状态成功", data=result)


@router.post(
    path="/user-services/a2a-servers/{server_id}/enabled",
    response_model=Response[AdminUserServiceEnabledResponse],
    summary="启停用户自建A2A服务",
    description="管理员启用/禁用用户自建A2A服务(仅owner_user_id非空);"
                "平台服务请使用原管理接口;响应不包含任何凭证字段",
)
async def set_user_a2a_server_enabled(
        server_id: str,
        request: UpdateEnabledRequest,
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(get_current_user),
) -> Response[AdminUserServiceEnabledResponse]:
    """启用或停用用户自建 A2A 服务

    Args:
        server_id: 用户自建服务 ID
    """
    result = await admin_service.set_user_a2a_server_enabled(
        server_id, request.enabled, operator_id=current_user.id,
    )
    return Response.success(msg="更新A2A服务启停状态成功", data=result)


# ==================== 所有权转移(仅超管) ====================

@router.post(
    path="/bots/{bot_id}/transfer",
    response_model=Response[AdminOwnershipTransferResponse],
    summary="转移Bot所有权",
    description="将他人自建Bot转移给指定接收人(仅改属主,配置/版本/ACL/入站凭证不变);仅超级管理员可操作",
)
async def transfer_bot(
        bot_id: str,
        request: AdminOwnershipTransferRequest,
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(get_current_user),
) -> Response[AdminOwnershipTransferResponse]:
    """转移 Bot 归属

    Args:
        bot_id: Bot ID
    """
    result = await admin_service.transfer_bot(
        bot_id, request.to_user_id, operator_id=current_user.id,
    )
    return Response.success(msg="转移Bot所有权成功", data=result)


@router.post(
    path="/user-services/mcp-servers/{server_name}/transfer",
    response_model=Response[AdminOwnershipTransferResponse],
    summary="转移自建MCP所有权",
    description="将用户自建MCP转移给指定接收人(仅改属主,配置与密钥不变);仅超级管理员可操作",
)
async def transfer_user_mcp_server(
        server_name: str,
        request: AdminOwnershipTransferRequest,
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(get_current_user),
) -> Response[AdminOwnershipTransferResponse]:
    """转移用户自建 MCP 服务归属

    Args:
        server_name: MCP 服务名
    """
    result = await admin_service.transfer_user_mcp_server(
        server_name, request.to_user_id, operator_id=current_user.id,
    )
    return Response.success(msg="转移自建MCP所有权成功", data=result)


@router.post(
    path="/user-services/a2a-servers/{server_id}/transfer",
    response_model=Response[AdminOwnershipTransferResponse],
    summary="转移自建A2A所有权",
    description="将用户自建A2A转移给指定接收人(仅改属主,凭证不变);仅超级管理员可操作",
)
async def transfer_user_a2a_server(
        server_id: str,
        request: AdminOwnershipTransferRequest,
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(get_current_user),
) -> Response[AdminOwnershipTransferResponse]:
    """转移用户自建 A2A 服务归属

    Args:
        server_id: 用户自建服务 ID
    """
    result = await admin_service.transfer_user_a2a_server(
        server_id, request.to_user_id, operator_id=current_user.id,
    )
    return Response.success(msg="转移自建A2A所有权成功", data=result)


# ==================== 资产总览(仅超管) ====================

@router.get(
    path="/assets/overview",
    response_model=Response[AdminAssetOverviewResponse],
    summary="资产总览",
    description=(
        "按资产类型汇总 + 按属主分页明细(Bot/MCP/A2A/个人技能/入站凭证)。"
        "固定聚合查询,无N+1;只返回计数与用户基础信息,不返回URL/凭证/资产明细。"
        "仅超级管理员可访问。"
    ),
)
async def get_asset_overview(
        page: int = Query(default=1, ge=1, description="页码(从1开始)"),
        page_size: int = Query(default=20, ge=1, le=100, description="每页数量(1-100)"),
        search: Optional[str] = Query(default=None, description="按用户名/显示名/手机号模糊搜索"),
        role: Optional[str] = Query(default=None, description="按角色过滤(super_admin/admin/user)"),
        admin_service: AdminService = Depends(get_admin_service),
) -> Response[AdminAssetOverviewResponse]:
    """查询资产总览

    Args:
        page: 页码
        page_size: 每页数量
        search: 模糊搜索
        role: 按角色筛选
    """
    result = await admin_service.get_asset_overview(
        page=page, page_size=page_size, search=search, role=role,
    )
    return Response.success(msg="获取资产总览成功", data=result)


# ==================== 孤儿资产(仅超管) ====================

@router.get(
    path="/assets/orphans",
    response_model=Response[AdminOrphanAssetsResponse],
    summary="孤儿资产报告",
    description="盘点属主已不存在的技能/Bot/MCP/A2A及绑定已删Bot的会话(只读,不删数据);仅超级管理员可操作",
)
async def list_orphan_assets(
        sample_limit: int = Query(default=20, ge=1, le=100, description="每类样例条数"),
        admin_service: AdminService = Depends(get_admin_service),
) -> Response[AdminOrphanAssetsResponse]:
    """列出无归属的孤儿资产

    Args:
        sample_limit: 每个分组返回的样例数量
    """
    result = await admin_service.get_orphan_assets(sample_limit)
    return Response.success(msg="获取孤儿资产报告成功", data=result)


@router.post(
    path="/assets/orphans/skills/archive",
    response_model=Response[AdminArchiveOrphanSkillsResponse],
    summary="归档孤儿技能",
    description="批量归档属主已不存在的个人技能(不删数据,可恢复);仅超级管理员可操作",
)
async def archive_orphan_skills(
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(get_current_user),
) -> Response[AdminArchiveOrphanSkillsResponse]:
    """归档无归属的孤儿技能

    Args:
        admin_service: 管理端应用服务（依赖注入）
        current_user: 当前登录用户（依赖注入）
    """
    result = await admin_service.archive_orphan_skills(operator_id=current_user.id)
    return Response.success(msg="归档孤儿技能完成", data=result)
