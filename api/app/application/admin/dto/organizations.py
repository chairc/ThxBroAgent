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

"""管理端组织、成员与候选用户 DTO。"""
from typing import List, Optional

from pydantic import BaseModel, Field

from app.application.admin.dto.pagination import PaginationMeta


class AdminOrganizationItem(BaseModel):
    """管理端组织列表项"""
    org_id: str = Field(..., description="组织ID")
    slug: str = Field(..., description="组织唯一标识")
    name: str = Field(..., description="组织名称")
    description: str = Field("", description="组织描述")
    owner_user_id: str = Field(..., description="属主用户ID")
    owner_username: Optional[str] = Field(None, description="属主用户名")
    status: str = Field(..., description="组织状态(active/archived)")
    member_count: int = Field(0, description="成员数")
    plan_key: Optional[str] = Field(None, description="组织订阅计划(无订阅为null)")
    plan_name: Optional[str] = Field(None, description="组织订阅计划名称(无订阅为null)")
    created_at: Optional[str] = Field(None, description="创建时间")


class AdminOrganizationListResponse(BaseModel):
    """组织列表响应(分页)"""
    organizations: List[AdminOrganizationItem] = Field(default_factory=list)
    pagination: PaginationMeta


class AdminOrganizationRoleBrief(BaseModel):
    """组织内角色摘要"""
    role_id: str = Field(..., description="角色ID")
    key: str = Field(..., description="角色标识")
    name: str = Field(..., description="角色名称")


class AdminOrgMemberItem(BaseModel):
    """组织成员列表项"""
    user_id: str = Field(..., description="用户ID")
    username: str = Field(..., description="用户名")
    display_name: Optional[str] = Field(None, description="显示名称")
    email: Optional[str] = Field(None, description="邮箱")
    platform_role: str = Field(..., description="平台身份(super_admin/admin/user)")
    member_status: str = Field(..., description="成员状态(active/suspended)")
    role_ids: List[str] = Field(default_factory=list, description="组织内角色ID列表")
    roles: List[AdminOrganizationRoleBrief] = Field(
        default_factory=list, description="组织内角色摘要",
    )
    joined_at: Optional[str] = Field(None, description="加入时间")


class AdminOrgMemberListResponse(BaseModel):
    """组织成员列表响应"""
    org_id: str = Field(..., description="组织ID")
    members: List[AdminOrgMemberItem] = Field(default_factory=list)


class CreateOrganizationRequest(BaseModel):
    """新建组织请求"""
    slug: str = Field(..., min_length=2, max_length=64, description="组织唯一标识")
    name: str = Field(..., min_length=1, max_length=128, description="组织名称")
    description: str = Field("", max_length=1000, description="组织描述")
    owner_user_id: str = Field(..., min_length=1, description="属主用户ID")
    plan_key: Optional[str] = Field(None, description="初始订阅计划(可空)")


class UpdateOrganizationRequest(BaseModel):
    """更新组织请求(部分更新)"""
    slug: Optional[str] = Field(None, min_length=2, max_length=64, description="组织唯一标识")
    name: Optional[str] = Field(None, min_length=1, max_length=128)
    description: Optional[str] = Field(None, max_length=1000)
    status: Optional[str] = Field(None, description="组织状态(active/archived)")
    owner_user_id: Optional[str] = Field(None, description="新属主用户ID")


class AddOrganizationMemberRequest(BaseModel):
    """添加组织成员请求"""
    user_id: str = Field(..., min_length=1, description="用户ID")
    role_ids: List[str] = Field(default_factory=list, description="组织内角色ID列表")


class UpdateOrganizationMemberRolesRequest(BaseModel):
    """覆盖组织成员角色请求"""
    role_ids: List[str] = Field(default_factory=list, description="组织内角色ID列表")


class AdminOrgUserCandidate(BaseModel):
    """可加入组织的普通用户候选"""
    user_id: str = Field(..., description="用户ID")
    username: str = Field(..., description="用户名")
    display_name: Optional[str] = Field(None, description="显示名称")
    email: Optional[str] = Field(None, description="邮箱")


class AdminOrgUserCandidateListResponse(BaseModel):
    """可加入组织的普通用户候选列表"""
    users: List[AdminOrgUserCandidate] = Field(default_factory=list)
    pagination: PaginationMeta
