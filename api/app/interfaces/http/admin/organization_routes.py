#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""组织管理路由。

平台超管可维护组织目录；组织 owner/admin 通过组织作用域接口自助管理
成员与组织角色，数据严格限定在当前组织。
"""
import logging
from typing import Optional

from fastapi import APIRouter, Depends, Query

from app.application.admin.models import (
    AddOrganizationMemberRequest,
    AdminOrgMemberItem,
    AdminOrgMemberListResponse,
    AdminOrganizationItem,
    AdminOrganizationListResponse,
    AdminOrgUserCandidateListResponse,
    CreateOrganizationRequest,
    UpdateOrganizationMemberRolesRequest,
    UpdateOrganizationRequest,
)
from app.application.admin.service import AdminService
from app.bootstrap.wiring.admin import get_admin_service
from app.domain.identity.models.user import User
from app.interfaces.http.dependencies import get_current_user
from app.interfaces.schemas.base import Response

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin", tags=["系统管理"])


@router.get(
    path="/organizations",
    response_model=Response[AdminOrganizationListResponse],
    summary="组织列表(超级管理员)",
    description="分页查询组织，含成员数与组织订阅计划；受组织/RBAC 开关保护",
)
async def list_organizations(
        page: int = Query(default=1, ge=1, description="页码(从1开始)"),
        page_size: int = Query(default=20, ge=1, le=100, description="每页数量(1-100)"),
        search: Optional[str] = Query(default=None, description="名称或 slug 关键词"),
        status: Optional[str] = Query(default=None, description="组织状态(active/archived)"),
        admin_service: AdminService = Depends(get_admin_service),
) -> Response[AdminOrganizationListResponse]:
    """分页查询组织

    Args:
        page: 页码
        page_size: 每页数量
        search: 关键词
        status: 组织状态
        admin_service: 管理服务
    """
    organizations, pagination = await admin_service.list_organizations(
        page=page, page_size=page_size, search=search, status=status,
    )
    return Response.success(data=AdminOrganizationListResponse(
        organizations=organizations, pagination=pagination,
    ))


@router.post(
    path="/organizations",
    response_model=Response[AdminOrganizationItem],
    summary="新建组织(超级管理员)",
    description="新建组织，自动把属主加为成员并授予内置 owner 角色",
)
async def create_organization(
        request: CreateOrganizationRequest,
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(get_current_user),
) -> Response[AdminOrganizationItem]:
    """新建组织

    Args:
        request: 新建请求
        admin_service: 管理服务
        current_user: 当前用户
    """
    organization = await admin_service.create_organization(
        slug=request.slug,
        name=request.name,
        description=request.description,
        owner_user_id=request.owner_user_id,
        plan_key=request.plan_key,
        operator_id=current_user.id,
    )
    return Response.success(data=organization, msg="Organization created")


@router.get(
    path="/my-organizations",
    response_model=Response[list[AdminOrganizationItem]],
    summary="我管理的组织",
    description="返回当前用户以 owner/admin 身份加入的组织；普通成员不会出现在列表中",
)
async def list_my_organizations(
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(get_current_user),
) -> Response[list[AdminOrganizationItem]]:
    """查询当前用户可管理的组织

    Args:
        admin_service: 管理服务
        current_user: 当前用户
    """
    items = await admin_service.list_my_organizations(operator=current_user)
    return Response.success(data=items)


@router.get(
    path="/organizations/{org_id}",
    response_model=Response[AdminOrganizationItem],
    summary="组织详情(组织作用域)",
    description="组织 owner/admin 与超管可读取当前组织详情",
)
async def get_organization(
        org_id: str,
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(get_current_user),
) -> Response[AdminOrganizationItem]:
    """查询组织详情

    Args:
        org_id: 组织 ID
        admin_service: 管理服务
        current_user: 当前用户
    """
    organization = await admin_service.get_organization(org_id=org_id, operator=current_user)
    return Response.success(data=organization)


@router.put(
    path="/organizations/{org_id}",
    response_model=Response[AdminOrganizationItem],
    summary="更新组织",
    description="组织 owner 可改标识 / 名称 / 描述 / 转移属主；超管可归档。计划变更走组织订阅端点",
)
async def update_organization(
        org_id: str,
        request: UpdateOrganizationRequest,
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(get_current_user),
) -> Response[AdminOrganizationItem]:
    """更新组织

    Args:
        org_id: 组织 ID
        request: 更新请求
        admin_service: 管理服务
        current_user: 当前用户
    """
    organization = await admin_service.update_organization(
        org_id=org_id,
        name=request.name,
        description=request.description,
        status=request.status,
        owner_user_id=request.owner_user_id,
        slug=request.slug,
        operator=current_user,
    )
    return Response.success(data=organization, msg="Organization updated")


@router.delete(
    path="/organizations/{org_id}",
    response_model=Response[dict],
    summary="删除组织(超级管理员)",
    description="删除组织并级联清理成员、组织角色与授权，同时清理组织订阅；不可恢复",
)
async def delete_organization(
        org_id: str,
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(get_current_user),
) -> Response[dict]:
    """删除组织

    Args:
        org_id: 组织 ID
        admin_service: 管理服务
        current_user: 当前用户
    """
    await admin_service.delete_organization(org_id=org_id, operator=current_user)
    return Response.success(msg="Organization deleted")


@router.get(
    path="/organizations/{org_id}/members",
    response_model=Response[AdminOrgMemberListResponse],
    summary="组织成员列表(组织作用域)",
    description="组织 owner/admin 与超管可读取；返回成员身份、平台身份与组织内角色",
)
async def list_organization_members(
        org_id: str,
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(get_current_user),
) -> Response[AdminOrgMemberListResponse]:
    """查询组织成员

    Args:
        org_id: 组织 ID
        admin_service: 管理服务
        current_user: 当前用户
    """
    members = await admin_service.list_organization_members(
        org_id=org_id, operator=current_user,
    )
    return Response.success(data=AdminOrgMemberListResponse(org_id=org_id, members=members))


@router.post(
    path="/organizations/{org_id}/members",
    response_model=Response[AdminOrgMemberItem],
    summary="添加组织成员(组织作用域)",
    description="把普通用户加入组织并授予组织内角色；非普通用户会被拒绝",
)
async def add_organization_member(
        org_id: str,
        request: AddOrganizationMemberRequest,
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(get_current_user),
) -> Response[AdminOrgMemberItem]:
    """添加组织成员

    Args:
        org_id: 组织 ID
        request: 成员请求
        admin_service: 管理服务
        current_user: 当前用户
    """
    member = await admin_service.add_organization_member(
        org_id=org_id,
        user_id=request.user_id,
        role_ids=request.role_ids,
        operator_id=current_user.id,
        operator=current_user,
    )
    return Response.success(data=member, msg="Member added")


@router.delete(
    path="/organizations/{org_id}/members/{user_id}",
    response_model=Response[dict],
    summary="移除组织成员(组织作用域)",
    description="移除成员并撤销其组织内角色；组织属主不可移除",
)
async def remove_organization_member(
        org_id: str,
        user_id: str,
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(get_current_user),
) -> Response[dict]:
    """移除组织成员

    Args:
        org_id: 组织 ID
        user_id: 用户 ID
        admin_service: 管理服务
        current_user: 当前用户
    """
    await admin_service.remove_organization_member(
        org_id=org_id, user_id=user_id, operator=current_user,
    )
    return Response.success(msg="Member removed")


@router.get(
    path="/organizations/{org_id}/candidates",
    response_model=Response[AdminOrgUserCandidateListResponse],
    summary="可加入组织的普通用户",
    description="组织 owner/admin 搜索尚未加入的普通用户；不返回管理员与超管",
)
async def search_organization_candidates(
        org_id: str,
        search: Optional[str] = Query(default=None, description="用户名/手机号/显示名关键词"),
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=20, ge=1, le=100),
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(get_current_user),
) -> Response[AdminOrgUserCandidateListResponse]:
    """搜索可加入组织的普通用户

    Args:
        org_id: 组织 ID
        search: 关键词
        page: 页码
        page_size: 每页数量
        admin_service: 管理服务
        current_user: 当前用户
    """
    users, pagination = await admin_service.search_organization_candidates(
        org_id=org_id, operator=current_user,
        search=search, page=page, page_size=page_size,
    )
    return Response.success(data=AdminOrgUserCandidateListResponse(
        users=users, pagination=pagination,
    ))


@router.get(
    path="/organizations/{org_id}/users",
    response_model=Response[AdminOrgMemberListResponse],
    summary="组织用户列表",
    description="组织用户管理页复用成员列表；仅返回当前组织成员",
)
async def list_organization_users(
        org_id: str,
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(get_current_user),
) -> Response[AdminOrgMemberListResponse]:
    """查询组织用户

    Args:
        org_id: 组织 ID
        admin_service: 管理服务
        current_user: 当前用户
    """
    members = await admin_service.list_organization_members(
        org_id=org_id, operator=current_user,
    )
    return Response.success(data=AdminOrgMemberListResponse(org_id=org_id, members=members))


@router.post(
    path="/organizations/{org_id}/users",
    response_model=Response[AdminOrgMemberItem],
    summary="添加组织用户",
    description="同添加组织成员",
)
async def add_organization_user(
        org_id: str,
        request: AddOrganizationMemberRequest,
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(get_current_user),
) -> Response[AdminOrgMemberItem]:
    """添加组织用户

    Args:
        org_id: 组织 ID
        request: 成员请求
        admin_service: 管理服务
        current_user: 当前用户
    """
    member = await admin_service.add_organization_member(
        org_id=org_id,
        user_id=request.user_id,
        role_ids=request.role_ids,
        operator_id=current_user.id,
        operator=current_user,
    )
    return Response.success(data=member, msg="Member added")


@router.put(
    path="/organizations/{org_id}/users/{user_id}",
    response_model=Response[AdminOrgMemberItem],
    summary="更新组织用户角色",
    description="覆盖成员的组织内角色；属主角色只能通过转移所有权变更",
)
async def update_organization_user(
        org_id: str,
        user_id: str,
        request: UpdateOrganizationMemberRolesRequest,
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(get_current_user),
) -> Response[AdminOrgMemberItem]:
    """更新组织用户角色

    Args:
        org_id: 组织 ID
        user_id: 用户 ID
        request: 角色覆盖请求
        admin_service: 管理服务
        current_user: 当前用户
    """
    member = await admin_service.update_organization_member_roles(
        org_id=org_id, user_id=user_id, role_ids=request.role_ids, operator=current_user,
    )
    return Response.success(data=member, msg="Member roles updated")


@router.delete(
    path="/organizations/{org_id}/users/{user_id}",
    response_model=Response[dict],
    summary="移除组织用户",
    description="同移除组织成员",
)
async def remove_organization_user(
        org_id: str,
        user_id: str,
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(get_current_user),
) -> Response[dict]:
    """移除组织用户

    Args:
        org_id: 组织 ID
        user_id: 用户 ID
        admin_service: 管理服务
        current_user: 当前用户
    """
    await admin_service.remove_organization_member(
        org_id=org_id, user_id=user_id, operator=current_user,
    )
    return Response.success(msg="Member removed")
