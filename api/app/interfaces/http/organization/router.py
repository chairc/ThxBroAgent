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

"""组织控制台路由（独立于 admin 体系）。

路由前缀: /organization, tags=["组织控制台"]
鉴权: 路由策略组织作用域 + `org.*` 动作码；`ORGANIZATION_CONSOLE_ENABLED=off`
时按不存在处理(404)。
"""
import logging
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.application.organization.service import OrganizationConsoleService
from app.application.identity.authz_audit_service import AuthzAuditQueryService
from app.bootstrap.wiring.identity import get_authz_audit_query_service
from app.bootstrap.wiring.organization import get_organization_console_service
from app.core.features import is_organization_console_enabled
from app.domain.identity.models.user import User
from app.interfaces.http.dependencies import get_current_user
from app.interfaces.schemas.base import Response
from app.interfaces.schemas.authz_audit import (
    AuthzAuditListResponse,
    to_event_item,
    to_naive_datetime,
    to_pagination,
)
from app.interfaces.http.organization.schemas import (
    AddMemberRequest,
    CreateRoleRequest,
    DeleteResultResponse,
    OrganizationItem,
    OrganizationMemberItem,
    OrganizationMemberListResponse,
    OrganizationPagination,
    OrganizationRoleBrief,
    PermissionItem,
    PermissionListResponse,
    RoleItem,
    RoleListResponse,
    UpdateMemberRolesRequest,
    UpdateOrganizationRequest,
    UpdateRoleRequest,
    UserCandidateItem,
    UserCandidateListResponse,
)

logger = logging.getLogger(__name__)


def require_organization_console_enabled() -> None:
    """功能开关守卫：关闭时按不存在处理

    Raises:
        HTTPException: 开关关闭时返回 404
    """
    if not is_organization_console_enabled():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")


router = APIRouter(
    prefix="/organization",
    tags=["组织控制台"],
    dependencies=[Depends(require_organization_console_enabled)],
)


def _organization_item(item) -> OrganizationItem:
    """应用层组织项 → 控制台响应项"""
    return OrganizationItem(**item.model_dump())


def _member_item(item) -> OrganizationMemberItem:
    """应用层成员项 → 控制台响应项"""
    data = item.model_dump()
    data["roles"] = [OrganizationRoleBrief(**role) for role in data.get("roles", [])]
    return OrganizationMemberItem(**data)


def _role_item(item) -> RoleItem:
    """应用层角色项 → 控制台响应项"""
    return RoleItem(**item.model_dump())


def _permission_response(data) -> PermissionListResponse:
    """应用层权限目录 → 控制台响应"""
    return PermissionListResponse(
        permissions=[PermissionItem(**item.model_dump()) for item in data.permissions],
        categories={
            key: [PermissionItem(**item.model_dump()) for item in items]
            for key, items in data.categories.items()
        },
    )


@router.get(
    path="/organizations",
    response_model=Response[list[OrganizationItem]],
    summary="我可管理的组织",
    description="返回当前用户以 owner/admin 身份加入的组织；普通成员不出现",
)
async def list_manageable_organizations(
        service: OrganizationConsoleService = Depends(get_organization_console_service),
        current_user: User = Depends(get_current_user),
) -> Response[list[OrganizationItem]]:
    """查询当前用户可管理的组织

    Args:
        service: 组织控制台服务
        current_user: 当前用户
    """
    items = await service.list_manageable(operator=current_user)
    return Response.success(data=[_organization_item(item) for item in items])


@router.get(
    path="/organizations/{org_id}",
    response_model=Response[OrganizationItem],
    summary="组织详情",
    description="组织成员可读；非成员按无权限处理",
)
async def get_organization(
        org_id: str,
        service: OrganizationConsoleService = Depends(get_organization_console_service),
        current_user: User = Depends(get_current_user),
) -> Response[OrganizationItem]:
    """查询组织详情

    Args:
        org_id: 组织 ID
        service: 组织控制台服务
        current_user: 当前用户
    """
    organization = await service.get(org_id=org_id, operator=current_user)
    return Response.success(data=_organization_item(organization))


@router.put(
    path="/organizations/{org_id}",
    response_model=Response[OrganizationItem],
    summary="更新组织信息",
    description="需 org.write；属主可改名 / 改描述 / 转移属主，超管可归档",
)
async def update_organization(
        org_id: str,
        request: UpdateOrganizationRequest,
        service: OrganizationConsoleService = Depends(get_organization_console_service),
        current_user: User = Depends(get_current_user),
) -> Response[OrganizationItem]:
    """更新组织信息

    Args:
        org_id: 组织 ID
        request: 更新请求
        service: 组织控制台服务
        current_user: 当前用户
    """
    organization = await service.update(
        org_id=org_id,
        operator=current_user,
        name=request.name,
        description=request.description,
        status=request.status,
        owner_user_id=request.owner_user_id,
    )
    return Response.success(msg="Organization updated", data=_organization_item(organization))


@router.get(
    path="/organizations/{org_id}/members",
    response_model=Response[OrganizationMemberListResponse],
    summary="组织成员列表",
    description="需 org.read；返回成员平台身份与组织内角色",
)
async def list_members(
        org_id: str,
        service: OrganizationConsoleService = Depends(get_organization_console_service),
        current_user: User = Depends(get_current_user),
) -> Response[OrganizationMemberListResponse]:
    """查询组织成员

    Args:
        org_id: 组织 ID
        service: 组织控制台服务
        current_user: 当前用户
    """
    members = await service.list_members(org_id=org_id, operator=current_user)
    return Response.success(data=OrganizationMemberListResponse(
        org_id=org_id,
        members=[_member_item(item) for item in members],
    ))


@router.post(
    path="/organizations/{org_id}/members",
    response_model=Response[OrganizationMemberItem],
    summary="添加组织成员",
    description="需 org.member.invite；仅普通用户可加入组织",
)
async def add_member(
        org_id: str,
        request: AddMemberRequest,
        service: OrganizationConsoleService = Depends(get_organization_console_service),
        current_user: User = Depends(get_current_user),
) -> Response[OrganizationMemberItem]:
    """添加组织成员

    Args:
        org_id: 组织 ID
        request: 成员请求
        service: 组织控制台服务
        current_user: 当前用户
    """
    member = await service.add_member(
        org_id=org_id,
        user_id=request.user_id,
        role_ids=request.role_ids,
        operator=current_user,
    )
    return Response.success(msg="Member added", data=_member_item(member))


@router.put(
    path="/organizations/{org_id}/members/{user_id}",
    response_model=Response[OrganizationMemberItem],
    summary="调整成员组织角色",
    description="需 org.user.write；属主角色只能通过转移所有权变更",
)
async def update_member_roles(
        org_id: str,
        user_id: str,
        request: UpdateMemberRolesRequest,
        service: OrganizationConsoleService = Depends(get_organization_console_service),
        current_user: User = Depends(get_current_user),
) -> Response[OrganizationMemberItem]:
    """覆盖成员组织角色

    Args:
        org_id: 组织 ID
        user_id: 目标用户 ID
        request: 角色覆盖请求
        service: 组织控制台服务
        current_user: 当前用户
    """
    member = await service.update_member_roles(
        org_id=org_id, user_id=user_id, role_ids=request.role_ids, operator=current_user,
    )
    return Response.success(msg="Member roles updated", data=_member_item(member))


@router.delete(
    path="/organizations/{org_id}/members/{user_id}",
    response_model=Response[DeleteResultResponse],
    summary="移除组织成员",
    description="需 org.member.remove；组织属主不可移除",
)
async def remove_member(
        org_id: str,
        user_id: str,
        service: OrganizationConsoleService = Depends(get_organization_console_service),
        current_user: User = Depends(get_current_user),
) -> Response[DeleteResultResponse]:
    """移除组织成员

    Args:
        org_id: 组织 ID
        user_id: 目标用户 ID
        service: 组织控制台服务
        current_user: 当前用户
    """
    await service.remove_member(org_id=org_id, user_id=user_id, operator=current_user)
    return Response.success(msg="Member removed", data=DeleteResultResponse(deleted=True))


@router.get(
    path="/organizations/{org_id}/candidates",
    response_model=Response[UserCandidateListResponse],
    summary="可加入组织的普通用户",
    description="需 org.member.invite；不返回管理员与超管",
)
async def search_candidates(
        org_id: str,
        search: Optional[str] = Query(default=None, description="用户名/手机号/显示名关键词"),
        exact: Optional[str] = Query(default=None, description="用户名或手机号精确匹配"),
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=20, ge=1, le=100),
        service: OrganizationConsoleService = Depends(get_organization_console_service),
        current_user: User = Depends(get_current_user),
) -> Response[UserCandidateListResponse]:
    """搜索可加入组织的普通用户

    Args:
        org_id: 组织 ID
        search: 关键词
        exact: 用户名或手机号精确匹配
        page: 页码
        page_size: 每页数量
        service: 组织控制台服务
        current_user: 当前用户
    """
    users, pagination = await service.search_candidates(
        org_id=org_id, operator=current_user,
        search=search, exact=exact, page=page, page_size=page_size,
    )
    return Response.success(data=UserCandidateListResponse(
        users=[UserCandidateItem(**item.model_dump()) for item in users],
        pagination=OrganizationPagination(**pagination.model_dump()),
    ))


@router.get(
    path="/organizations/{org_id}/roles",
    response_model=Response[RoleListResponse],
    summary="组织角色列表",
    description="需 org.read；返回内置模板与当前组织自定义角色",
)
async def list_roles(
        org_id: str,
        service: OrganizationConsoleService = Depends(get_organization_console_service),
        current_user: User = Depends(get_current_user),
) -> Response[RoleListResponse]:
    """查询组织角色

    Args:
        org_id: 组织 ID
        service: 组织控制台服务
        current_user: 当前用户
    """
    roles = await service.list_roles(org_id=org_id, operator=current_user)
    return Response.success(data=RoleListResponse(roles=[_role_item(item) for item in roles]))


@router.post(
    path="/organizations/{org_id}/roles",
    response_model=Response[RoleItem],
    summary="创建自定义组织角色",
    description="需 org.role.manage；权限码必须来自组织可配置目录且不超过自身有效权限",
)
async def create_role(
        org_id: str,
        request: CreateRoleRequest,
        service: OrganizationConsoleService = Depends(get_organization_console_service),
        current_user: User = Depends(get_current_user),
) -> Response[RoleItem]:
    """创建组织角色

    Args:
        org_id: 组织 ID
        request: 创建请求
        service: 组织控制台服务
        current_user: 当前用户
    """
    role = await service.create_role(
        org_id=org_id,
        operator=current_user,
        key=request.key,
        name=request.name,
        description=request.description,
        permission_codes=request.permission_codes,
    )
    return Response.success(msg="Role created", data=_role_item(role))


@router.put(
    path="/organizations/{org_id}/roles/{role_id}",
    response_model=Response[RoleItem],
    summary="更新组织角色",
    description="需 org.role.manage；内置 owner/admin 只读",
)
async def update_role(
        org_id: str,
        role_id: str,
        request: UpdateRoleRequest,
        service: OrganizationConsoleService = Depends(get_organization_console_service),
        current_user: User = Depends(get_current_user),
) -> Response[RoleItem]:
    """更新组织角色

    Args:
        org_id: 组织 ID
        role_id: 角色 ID
        request: 更新请求
        service: 组织控制台服务
        current_user: 当前用户
    """
    role = await service.update_role(
        org_id=org_id,
        role_id=role_id,
        operator=current_user,
        name=request.name,
        description=request.description,
        permission_codes=request.permission_codes,
    )
    return Response.success(msg="Role updated", data=_role_item(role))


@router.delete(
    path="/organizations/{org_id}/roles/{role_id}",
    response_model=Response[DeleteResultResponse],
    summary="删除组织角色",
    description="需 org.role.manage；系统角色或仍被授予的角色不可删除",
)
async def delete_role(
        org_id: str,
        role_id: str,
        service: OrganizationConsoleService = Depends(get_organization_console_service),
        current_user: User = Depends(get_current_user),
) -> Response[DeleteResultResponse]:
    """删除组织角色

    Args:
        org_id: 组织 ID
        role_id: 角色 ID
        service: 组织控制台服务
        current_user: 当前用户
    """
    await service.delete_role(org_id=org_id, role_id=role_id, operator=current_user)
    return Response.success(msg="Role deleted", data=DeleteResultResponse(deleted=True))


@router.get(
    path="/organizations/{org_id}/permissions",
    response_model=Response[PermissionListResponse],
    summary="组织可配置权限目录",
    description="需 org.read；服务端白名单过滤，不含任何平台管理权限码",
)
async def list_permissions(
        org_id: str,
        service: OrganizationConsoleService = Depends(get_organization_console_service),
        current_user: User = Depends(get_current_user),
) -> Response[PermissionListResponse]:
    """查询组织可配置权限目录

    Args:
        org_id: 组织 ID
        service: 组织控制台服务
        current_user: 当前用户
    """
    data = await service.list_permissions(org_id=org_id, operator=current_user)
    return Response.success(data=_permission_response(data))


@router.get(
    path="/organizations/{org_id}/authz-audit",
    response_model=Response[AuthzAuditListResponse],
    summary="组织授权审计",
    description="需 org.audit.read；强制按当前组织过滤，按时间倒序分页",
)
async def list_organization_authz_audit(
        org_id: str,
        action: Optional[str] = Query(default=None, description="动作筛选"),
        actor_user_id: Optional[str] = Query(default=None, description="操作者筛选"),
        target_user_id: Optional[str] = Query(default=None, description="目标用户筛选"),
        from_dt: Optional[datetime] = Query(default=None, alias="from", description="起始时间"),
        to_dt: Optional[datetime] = Query(default=None, alias="to", description="结束时间"),
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=50, ge=1, le=200),
        audit_service: AuthzAuditQueryService = Depends(get_authz_audit_query_service),
        current_user: User = Depends(get_current_user),
) -> Response[AuthzAuditListResponse]:
    """查询组织授权审计

    Args:
        org_id: 组织 ID
        action: 动作筛选
        actor_user_id: 操作者筛选
        target_user_id: 目标用户筛选
        from_dt: 起始时间
        to_dt: 结束时间
        page: 页码
        page_size: 每页数量
        audit_service: 审计查询服务
        current_user: 当前用户
    """
    events, total = await audit_service.query(
        operator=current_user,
        org_id=org_id,
        action=action,
        actor_user_id=actor_user_id,
        target_user_id=target_user_id,
        start=to_naive_datetime(from_dt),
        end=to_naive_datetime(to_dt),
        offset=(page - 1) * page_size,
        limit=page_size,
    )
    return Response.success(data=AuthzAuditListResponse(
        events=[to_event_item(event) for event in events],
        pagination=to_pagination(page, page_size, total),
    ))
