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

"""组织控制台请求 / 响应模型。

与 admin 体系的字段语义对齐，但类型独立定义，不引用 admin schema。
"""
from typing import List, Optional

from pydantic import BaseModel, Field


class OrganizationPagination(BaseModel):
    """分页元数据"""

    page: int = Field(..., description="当前页码(从1开始)")
    page_size: int = Field(..., description="每页数量")
    total: int = Field(..., description="总记录数")
    total_pages: int = Field(..., description="总页数")


class OrganizationItem(BaseModel):
    """组织信息"""

    org_id: str = Field(..., description="组织 ID")
    slug: str = Field(..., description="组织唯一标识")
    name: str = Field(..., description="组织名称")
    description: str = Field("", description="组织描述")
    owner_user_id: str = Field(..., description="属主用户 ID")
    owner_username: Optional[str] = Field(None, description="属主用户名")
    status: str = Field(..., description="组织状态(active/archived)")
    member_count: int = Field(0, description="成员数")
    plan_key: Optional[str] = Field(None, description="组织订阅计划")
    plan_name: Optional[str] = Field(None, description="组织订阅计划名称")
    created_at: Optional[str] = Field(None, description="创建时间")


class UpdateOrganizationRequest(BaseModel):
    """更新组织信息请求"""

    name: Optional[str] = Field(None, max_length=100, description="组织名称")
    description: Optional[str] = Field(None, max_length=500, description="组织描述")
    status: Optional[str] = Field(None, description="组织状态(active/archived)")
    owner_user_id: Optional[str] = Field(None, description="新属主用户 ID")


class OrganizationRoleBrief(BaseModel):
    """组织内角色摘要"""

    role_id: str = Field(..., description="角色 ID")
    key: str = Field(..., description="角色标识")
    name: str = Field(..., description="角色名称")


class OrganizationMemberItem(BaseModel):
    """组织成员"""

    user_id: str = Field(..., description="用户 ID")
    username: str = Field(..., description="用户名")
    display_name: Optional[str] = Field(None, description="显示名称")
    email: Optional[str] = Field(None, description="邮箱")
    platform_role: str = Field(..., description="平台身份(super_admin/admin/user)")
    member_status: str = Field(..., description="成员状态(active/suspended)")
    role_ids: List[str] = Field(default_factory=list, description="组织内角色 ID")
    roles: List[OrganizationRoleBrief] = Field(default_factory=list, description="组织内角色摘要")
    joined_at: Optional[str] = Field(None, description="加入时间")


class OrganizationMemberListResponse(BaseModel):
    """组织成员列表"""

    org_id: str = Field(..., description="组织 ID")
    members: List[OrganizationMemberItem] = Field(default_factory=list)


class AddMemberRequest(BaseModel):
    """添加组织成员请求"""

    user_id: str = Field(..., min_length=1, description="目标用户 ID")
    role_ids: List[str] = Field(default_factory=list, description="组织内角色 ID")


class UpdateMemberRolesRequest(BaseModel):
    """覆盖成员组织角色请求"""

    role_ids: List[str] = Field(default_factory=list, description="组织内角色 ID")


class UserCandidateItem(BaseModel):
    """可加入组织的普通用户"""

    user_id: str = Field(..., description="用户 ID")
    username: str = Field(..., description="用户名")
    display_name: Optional[str] = Field(None, description="显示名称")
    email: Optional[str] = Field(None, description="邮箱")


class UserCandidateListResponse(BaseModel):
    """普通用户候选列表"""

    users: List[UserCandidateItem] = Field(default_factory=list)
    pagination: OrganizationPagination


class PermissionItem(BaseModel):
    """组织可配置权限码"""

    code: str = Field(..., description="权限码")
    resource: str = Field(..., description="资源")
    action: str = Field(..., description="动作")
    category: str = Field(..., description="分类")
    surface: str = Field("", description="作用面")
    name: str = Field("", description="名称")
    description: str = Field("", description="说明")
    is_builtin: bool = Field(True, description="是否内置")


class PermissionListResponse(BaseModel):
    """组织可配置权限目录"""

    permissions: List[PermissionItem] = Field(default_factory=list)
    categories: dict[str, List[PermissionItem]] = Field(default_factory=dict)


class RoleItem(BaseModel):
    """组织角色"""

    role_id: str = Field(..., description="角色 ID")
    org_id: Optional[str] = Field(None, description="所属组织")
    key: str = Field(..., description="角色标识")
    name: str = Field(..., description="角色名称")
    description: str = Field("", description="角色描述")
    is_system: bool = Field(False, description="是否系统内置")
    scope: str = Field("organization", description="作用域")
    permission_codes: List[str] = Field(default_factory=list, description="权限码")
    assignment_count: int = Field(0, description="授予次数")


class RoleListResponse(BaseModel):
    """组织角色列表"""

    roles: List[RoleItem] = Field(default_factory=list)


class CreateRoleRequest(BaseModel):
    """创建组织角色请求"""

    key: str = Field(..., min_length=1, max_length=64, description="角色标识")
    name: str = Field(..., min_length=1, max_length=100, description="角色名称")
    description: str = Field("", max_length=500, description="角色描述")
    permission_codes: List[str] = Field(default_factory=list, description="权限码子集")


class UpdateRoleRequest(BaseModel):
    """更新组织角色请求"""

    name: Optional[str] = Field(None, max_length=100, description="角色名称")
    description: Optional[str] = Field(None, max_length=500, description="角色描述")
    permission_codes: Optional[List[str]] = Field(None, description="权限码子集")


class DeleteResultResponse(BaseModel):
    """删除结果"""

    deleted: bool = Field(..., description="是否已删除")
