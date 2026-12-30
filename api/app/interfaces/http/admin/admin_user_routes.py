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

"""管理端用户管理路由：用户 CRUD、状态/资料/密码、资产影响、删除与会话列表。

路由前缀: /admin, tags=["系统管理"]；权限由 `authz.policy` 统一判定。
"""
from typing import Dict, Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse

from app.application.admin.service import AdminService
from app.application.errors.exceptions import AssetDeletionBlockedError
from app.domain.identity.models.user import User
from app.interfaces.http.dependencies import get_current_user, get_request_locale
from app.interfaces.schemas.admin.admin import (
    AdminAssetImpactResponse,
    AdminUserItem,
    AdminUserListResponse,
    AdminUserSessionsResponse,
    CreateUserRequest,
    SetUserPasswordRequest,
    UpdateUserProfileRequest,
    UpdateUserRoleRequest,
    UpdateUserStatusRequest,
)
from app.interfaces.schemas.base import Response
from app.interfaces.schemas.sessions.session import ListSessionItem
from app.bootstrap.wiring.admin import get_admin_service

router = APIRouter(prefix="/admin", tags=["系统管理"])


# ==================== 用户管理 ====================

@router.post(
    path="/users",
    response_model=Response[AdminUserItem],
    summary="手动创建用户(平台管理员)",
    description="创建普通用户或管理员；密码只用于写入，不会返回",
)
async def create_user(
        request: CreateUserRequest,
        admin_service: AdminService = Depends(get_admin_service),
) -> Response[AdminUserItem]:
    """Create a user with the requested role and a hashed initial password."""
    user = await admin_service.create_user(
        username=request.username,
        password=request.password,
        phone=request.phone,
        email=request.email or "",
        role=request.role,
    )
    return Response.success(msg="User created", data=user)


@router.get(
    path="/users",
    response_model=Response[AdminUserListResponse],
    summary="获取用户列表(分页)",
    description="分页获取用户列表(含角色、状态、MCP/A2A权限摘要),需要管理员权限",
)
async def list_users(
        page: int = Query(default=1, ge=1, description="页码(从1开始)"),
        page_size: int = Query(default=20, ge=1, le=100, description="每页数量(1-100)"),
        mcp_server: Optional[str] = Query(default=None, description="按MCP服务名筛选(仅展示已授权该MCP的用户)"),
        a2a_server: Optional[str] = Query(default=None, description="按A2A服务ID筛选(仅展示已授权该A2A的用户)"),
        role: Optional[str] = Query(default=None, description="按角色筛选(super_admin/admin/user)"),
        search: Optional[str] = Query(default=None, description="按用户名/手机号/显示名模糊搜索"),
        admin_service: AdminService = Depends(get_admin_service),
) -> Response[AdminUserListResponse]:
    """分页查询用户列表

    Args:
        page: 页码，从 1 开始
        page_size: 每页数量，1-100
        mcp_server: 按已授权的 MCP 服务筛选
        a2a_server: 按已授权的 A2A 服务筛选
        role: 按角色筛选：super_admin/admin/user
        search: 按用户名/手机号/显示名模糊搜索
    """
    users, pagination = await admin_service.list_users(
        page, page_size, mcp_server, a2a_server, role, search,
    )
    return Response.success(
        msg="获取用户列表成功",
        data=AdminUserListResponse(users=users, pagination=pagination),
    )


@router.put(
    path="/users/{user_id}/role",
    response_model=Response[AdminUserItem],
    summary="更新用户角色",
    description="更新用户角色(admin/user),超级管理员不可被修改",
)
async def update_user_role(
        user_id: str,
        request: UpdateUserRoleRequest,
        admin_service: AdminService = Depends(get_admin_service),
) -> Response[AdminUserItem]:
    """更新用户角色

    Args:
        user_id: 用户 ID
    """
    user = await admin_service.update_user_role(user_id, request.role)
    return Response.success(msg="更新用户角色成功", data=user)


@router.put(
    path="/users/{user_id}/status",
    response_model=Response[AdminUserItem],
    summary="启用/禁用用户",
    description="启用或禁用用户,超级管理员不可被禁用,管理员不可禁用自己",
)
async def update_user_status(
        user_id: str,
        request: UpdateUserStatusRequest,
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(get_current_user),
) -> Response[AdminUserItem]:
    """启用或停用用户

    Args:
        user_id: 用户 ID
    """
    user = await admin_service.update_user_status(user_id, request.is_active, current_user.id)
    return Response.success(msg="更新用户状态成功", data=user)


@router.put(
    path="/users/{user_id}/profile",
    response_model=Response[AdminUserItem],
    summary="更新用户基本信息",
    description="更新用户显示名称/手机号/邮箱/头像(支持部分更新,仅传需要修改的字段)",
)
async def update_user_profile(
        user_id: str,
        request: UpdateUserProfileRequest,
        admin_service: AdminService = Depends(get_admin_service),
) -> Response[AdminUserItem]:
    """更新用户资料

    Args:
        user_id: 用户 ID
    """
    user = await admin_service.update_user_profile(
        user_id,
        display_name=request.display_name,
        phone=request.phone,
        email=request.email,
        avatar=request.avatar,
    )
    return Response.success(msg="更新用户基本信息成功", data=user)


@router.put(
    path="/users/{user_id}/password",
    response_model=Response[Optional[Dict]],
    summary="设置/重置用户登录密码",
    description="设置或重置用户的手机号+密码登录密码(8-64位)",
)
async def set_user_password(
        user_id: str,
        request: SetUserPasswordRequest,
        admin_service: AdminService = Depends(get_admin_service),
) -> Response[Optional[Dict]]:
    """设置用户登录密码

    Args:
        user_id: 用户 ID
    """
    await admin_service.set_user_password(user_id, request.password)
    return Response.success(msg="设置登录密码成功")


@router.get(
    path="/users/{user_id}/asset-impact",
    response_model=Response[AdminAssetImpactResponse],
    summary="用户资产影响预检",
    description="盘查用户自建Bot/MCP/A2A/技能/入站凭证/会话影响面(删除前预检,只读)",
)
async def get_user_asset_impact(
        user_id: str,
        admin_service: AdminService = Depends(get_admin_service),
        locale: str = Depends(get_request_locale),
) -> Response[AdminAssetImpactResponse]:
    """查询删除用户前的资产影响面

    Args:
        user_id: 用户 ID
        admin_service: 管理服务
        locale: 请求语言（资产处置文案按此渲染）
    """
    impact = await admin_service.get_user_asset_impact(user_id, locale=locale)
    return Response.success(msg="获取用户资产影响面成功", data=impact)


@router.delete(
    path="/users/{user_id}",
    response_model=Response[Optional[Dict]],
    summary="删除用户",
    description="删除用户(超级管理员账户不可删除);"
                "用户存在资产时需显式confirm_user_id,公开Bot/活跃入站凭证需额外放行位",
)
async def delete_user(
        user_id: str,
        confirm_user_id: Optional[str] = Query(
            None, description="显式确认: 必须等于待删除用户ID,否则存在资产时返回409",
        ),
        archive_assets: bool = Query(
            False,
            description="资源级处置: Bot归档并转交、自建MCP/A2A停用并转交、"
                        "个人技能归档、入站凭证吊销(先代码后外键,不删数据)",
        ),
        revoke_inbound: bool = Query(
            False, description="确认用户Bot入站凭证随删除失效(活跃凭证硬阻断放行位)",
        ),
        force_public: bool = Query(
            False, description="确认强制处理公开Bot(公开Bot硬阻断放行位,超管权限)",
        ),
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(get_current_user),
        locale: str = Depends(get_request_locale),
) -> Response[Optional[Dict]]:
    """删除用户并处置其资产

    Args:
        user_id: 用户 ID
        confirm_user_id: 显式确认值，必须等于待删除用户 ID
        archive_assets: 是否归档并转交用户资产
        revoke_inbound: 是否确认吊销 Bot 入站凭证
        force_public: 是否确认强制处理公开 Bot
        admin_service: 管理服务
        current_user: 当前用户
        locale: 请求语言（资产影响面文案按此渲染）
    """
    try:
        disposed = await admin_service.delete_user(
            user_id,
            confirm_user_id=confirm_user_id,
            archive_assets=archive_assets,
            revoke_inbound=revoke_inbound,
            force_public=force_public,
            operator_id=current_user.id,
            locale=locale,
        )
    except AssetDeletionBlockedError as exc:
        # 全局异常处理器不转发data, 这里显式返回统一Response以便前端展示影响面
        return JSONResponse(
            status_code=exc.status_code,
            content=Response.fail(
                exc.code,
                exc.msg,
                data={
                    "user_id": user_id,
                    "asset_impact": exc.impact.model_dump(mode="json") if exc.impact else {},
                    "remediation": exc.remediation,
                },
            ).model_dump(mode="json"),
        )
    return Response.success(msg="删除用户成功", data=disposed)


@router.get(
    path="/users/{user_id}/sessions",
    response_model=Response[AdminUserSessionsResponse],
    summary="获取用户会话列表",
    description="查看指定用户的全部任务会话(仅列表信息,不含事件详情)",
)
async def list_user_sessions(
        user_id: str,
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(get_current_user),
) -> Response[AdminUserSessionsResponse]:
    """查询指定用户的会话列表

    Args:
        user_id: 用户 ID
        admin_service: 管理端应用服务（依赖注入）
        current_user: 当前登录管理员
    """
    sessions = await admin_service.list_user_sessions(user_id, operator=current_user)
    return Response.success(
        msg="获取用户会话列表成功",
        data=AdminUserSessionsResponse(
            user_id=user_id,
            sessions=[
                ListSessionItem(
                    session_id=s.id,
                    title=s.title,
                    automation_task_id=s.automation_task_id,
                    automation_task_type=s.automation_task_type,
                    latest_message=s.latest_message,
                    latest_message_at=s.latest_message_at,
                    status=s.status,
                    unread_message_count=s.unread_message_count,
                )
                for s in sessions
            ],
        ),
    )
