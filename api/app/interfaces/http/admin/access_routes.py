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

"""角色与权限路由。

平台作用域的 `/admin/roles|permissions` 按 `admin.roles.read` / `admin.permissions.read`
读取、`admin.roles.write` 写入（角色授予仍仅超管）；`GET /admin/permissions/organization`
按 `admin.permissions.org.read` 提供组织角色权限目录；组织作用域的
`/admin/organizations/{org_id}/roles|permissions` 由组织 owner/admin 通过组织权限码自助管理。
"""
import logging
from typing import Optional

from fastapi import APIRouter, Depends, Query

from app.application.admin.models import (
    AdminEffectiveAccessResponse,
    AdminPermissionListResponse,
    AdminRoleItem,
    AdminRoleListResponse,
    CreateRoleRequest,
    UpdateRoleRequest,
    UpdateUserRolesRequest,
)
from app.application.admin.service import AdminService
from app.bootstrap.wiring.admin import get_admin_service
from app.domain.identity.models.user import User
from app.interfaces.http.dependencies import get_current_user
from app.interfaces.schemas.base import Response

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin", tags=["系统管理"])


@router.get(
    path="/permissions",
    response_model=Response[AdminPermissionListResponse],
    summary="权限码目录(平台管理员可读)",
    description="只读权限码目录，按分类分组；权限码不等于角色",
)
async def list_permissions(
        admin_service: AdminService = Depends(get_admin_service),
) -> Response[AdminPermissionListResponse]:
    """查询权限码目录

    Args:
        admin_service: 管理服务
    """
    return Response.success(data=await admin_service.list_permissions())


@router.get(
    path="/permissions/organization",
    response_model=Response[AdminPermissionListResponse],
    summary="组织角色权限目录(admin.permissions.org.read)",
    description="平台作用域只读目录，仅返回组织角色可配置权限码，供角色管理查看组织角色权限",
)
async def list_organization_role_permissions(
        admin_service: AdminService = Depends(get_admin_service),
) -> Response[AdminPermissionListResponse]:
    """查询组织角色可配置权限目录

    Args:
        admin_service: 管理服务
    """
    return Response.success(
        data=await admin_service.list_organization_role_permissions(),
    )


@router.get(
    path="/roles",
    response_model=Response[AdminRoleListResponse],
    summary="角色列表(平台管理员可读)",
    description="scope=organization 返回组织角色与系统模板；scope=platform 返回平台身份角色",
)
async def list_roles(
        org_id: Optional[str] = Query(default=None, description="组织 ID（空=系统内置）"),
        scope: str = Query(default="organization", description="作用域(organization/platform)"),
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(get_current_user),
) -> Response[AdminRoleListResponse]:
    """查询角色列表

    Args:
        org_id: 组织 ID
        scope: 作用域（organization=组织角色与模板；platform=平台身份角色）
        admin_service: 管理服务
        current_user: 当前用户
    """
    roles = await admin_service.list_roles(
        org_id=org_id, scope=scope, operator=current_user,
    )
    return Response.success(data=AdminRoleListResponse(roles=roles))


@router.post(
    path="/roles",
    response_model=Response[AdminRoleItem],
    summary="新建角色(admin.roles.write)",
    description="未传 org_id 时创建平台角色，传入时创建组织角色；权限码必须来自权限目录且不得超出操作者自身权限",
)
async def create_role(
        request: CreateRoleRequest,
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(get_current_user),
) -> Response[AdminRoleItem]:
    """新建角色

    Args:
        request: 新建请求
        admin_service: 管理服务
        current_user: 当前用户
    """
    role = await admin_service.create_role(
        org_id=request.org_id,
        key=request.key,
        name=request.name,
        description=request.description,
        permission_codes=request.permission_codes,
        operator=current_user,
    )
    return Response.success(data=role, msg="Role created")


@router.put(
    path="/roles/{role_id}",
    response_model=Response[AdminRoleItem],
    summary="更新角色(admin.roles.write)",
    description="super_admin 权限不可修改；权限码传入时全量覆盖且不得超出操作者自身权限",
)
async def update_role(
        role_id: str,
        request: UpdateRoleRequest,
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(get_current_user),
) -> Response[AdminRoleItem]:
    """更新角色

    Args:
        role_id: 角色 ID
        request: 更新请求
        admin_service: 管理服务
        current_user: 当前用户
    """
    role = await admin_service.update_role(
        role_id=role_id,
        name=request.name,
        description=request.description,
        permission_codes=request.permission_codes,
        operator=current_user,
    )
    return Response.success(data=role, msg="Role updated")


@router.delete(
    path="/roles/{role_id}",
    response_model=Response[dict],
    summary="删除角色(admin.roles.write)",
    description="系统角色或仍被授予的角色不可删除",
)
async def delete_role(
        role_id: str,
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(get_current_user),
) -> Response[dict]:
    """删除角色

    Args:
        role_id: 角色 ID
        admin_service: 管理服务
        current_user: 当前用户
    """
    await admin_service.delete_role(role_id=role_id, operator=current_user)
    return Response.success(msg="Role deleted")


@router.put(
    path="/users/{user_id}/roles",
    response_model=Response[AdminEffectiveAccessResponse],
    summary="覆盖用户角色授予(超级管理员)",
    description="org_id 为空表示平台级授予；传入组织时用户必须已是该组织成员",
)
async def set_user_roles(
        user_id: str,
        request: UpdateUserRolesRequest,
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(get_current_user),
) -> Response[AdminEffectiveAccessResponse]:
    """覆盖用户角色授予

    Args:
        user_id: 用户 ID
        request: 授予请求
        admin_service: 管理服务
        current_user: 当前用户
    """
    access = await admin_service.set_user_roles(
        user_id=user_id,
        org_id=request.org_id,
        role_ids=request.role_ids,
        operator_id=current_user.id,
        operator=current_user,
    )
    return Response.success(data=access, msg="Roles updated")


@router.get(
    path="/users/{user_id}/effective-access",
    response_model=Response[AdminEffectiveAccessResponse],
    summary="有效访问预览(平台管理员可读)",
    description="返回有效权限码与有效权益；仅用于展示，不参与接口鉴权",
)
async def get_user_effective_access(
        user_id: str,
        org_id: Optional[str] = Query(default=None, description="预览作用域组织 ID"),
        admin_service: AdminService = Depends(get_admin_service),
) -> Response[AdminEffectiveAccessResponse]:
    """查询用户有效访问

    Args:
        user_id: 用户 ID
        org_id: 组织 ID
        admin_service: 管理服务
    """
    access = await admin_service.get_user_effective_access(user_id=user_id, org_id=org_id)
    return Response.success(data=access)


@router.get(
    path="/organizations/{org_id}/permissions",
    response_model=Response[AdminPermissionListResponse],
    summary="组织权限目录",
    description="组织成员可读；组织 owner/admin 用它为组织角色配置权限",
)
async def list_organization_permissions(
        org_id: str,
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(get_current_user),
) -> Response[AdminPermissionListResponse]:
    """查询组织作用域权限目录

    Args:
        org_id: 组织 ID
        admin_service: 管理服务
        current_user: 当前用户
    """
    return Response.success(data=await admin_service.list_organization_permissions(
        org_id=org_id, operator=current_user,
    ))


@router.get(
    path="/organizations/{org_id}/roles",
    response_model=Response[AdminRoleListResponse],
    summary="组织角色列表",
    description="返回内置模板与当前组织自定义角色；组织 owner/admin 可管理",
)
async def list_organization_roles(
        org_id: str,
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(get_current_user),
) -> Response[AdminRoleListResponse]:
    """查询组织角色

    Args:
        org_id: 组织 ID
        admin_service: 管理服务
        current_user: 当前用户
    """
    roles = await admin_service.list_roles(
        org_id=org_id, scope="organization", operator=current_user,
    )
    return Response.success(data=AdminRoleListResponse(roles=roles))


@router.post(
    path="/organizations/{org_id}/roles",
    response_model=Response[AdminRoleItem],
    summary="新建组织自定义角色",
    description="组织 owner/admin 可创建；权限码不得超过自身有效权限",
)
async def create_organization_role(
        org_id: str,
        request: CreateRoleRequest,
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(get_current_user),
) -> Response[AdminRoleItem]:
    """新建组织角色

    Args:
        org_id: 组织 ID
        request: 新建请求
        admin_service: 管理服务
        current_user: 当前用户
    """
    role = await admin_service.create_role(
        org_id=org_id,
        key=request.key,
        name=request.name,
        description=request.description,
        permission_codes=request.permission_codes,
        operator=current_user,
    )
    return Response.success(data=role, msg="Role created")


@router.put(
    path="/organizations/{org_id}/roles/{role_id}",
    response_model=Response[AdminRoleItem],
    summary="更新组织角色",
    description="内置角色名称只读、权限可配置（owner/admin 亦可）；自定义角色可改名与配置权限",
)
async def update_organization_role(
        org_id: str,
        role_id: str,
        request: UpdateRoleRequest,
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(get_current_user),
) -> Response[AdminRoleItem]:
    """更新组织角色

    Args:
        org_id: 组织 ID
        role_id: 角色 ID
        request: 更新请求
        admin_service: 管理服务
        current_user: 当前用户
    """
    role = await admin_service.update_role(
        role_id=role_id,
        name=request.name,
        description=request.description,
        permission_codes=request.permission_codes,
        org_id=org_id,
        operator=current_user,
    )
    return Response.success(data=role, msg="Role updated")


@router.delete(
    path="/organizations/{org_id}/roles/{role_id}",
    response_model=Response[dict],
    summary="删除组织自定义角色",
    description="内置角色不可删除；仍被授予的角色需先解绑",
)
async def delete_organization_role(
        org_id: str,
        role_id: str,
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(get_current_user),
) -> Response[dict]:
    """删除组织角色

    Args:
        org_id: 组织 ID
        role_id: 角色 ID
        admin_service: 管理服务
        current_user: 当前用户
    """
    await admin_service.delete_role(
        role_id=role_id, org_id=org_id, operator=current_user,
    )
    return Response.success(msg="Role deleted")
