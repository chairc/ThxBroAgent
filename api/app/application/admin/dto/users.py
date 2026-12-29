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

"""管理端用户与用户会话 DTO。"""
from typing import List, Optional

from pydantic import BaseModel, Field

from app.application.admin.dto.pagination import PaginationMeta
from app.application.sessions.models import ListSessionItem


class AdminUserItem(BaseModel):
    """管理端用户列表项"""
    user_id: str = Field(..., description="用户ID")
    username: str = Field(..., description="用户名")
    phone: str = Field(default="", description="手机号")
    role: str = Field(..., description="用户角色(super_admin/admin/user)")
    role_name: Optional[str] = Field(None, description="角色显示名(来自角色表,可改名)")
    is_active: bool = Field(..., description="是否启用")
    display_name: Optional[str] = Field(None, description="显示名称")
    avatar: Optional[str] = Field(None, description="头像URL")
    email: Optional[str] = Field(None, description="邮箱")
    created_at: Optional[str] = Field(None, description="创建时间")
    mcp_count: int = Field(default=0, description="已授权平台MCP数量")
    a2a_count: int = Field(default=0, description="已授权平台A2A数量")
    org_count: int = Field(default=0, description="所属组织数量(组织/RBAC 开启后返回)")
    plan_key: Optional[str] = Field(None, description="生效订阅计划(订阅计划开启后返回)")
    plan_name: Optional[str] = Field(None, description="生效订阅计划名称(无订阅为null)")


class AdminUserListResponse(BaseModel):
    """用户列表响应(含分页元数据)"""
    users: List[AdminUserItem]
    pagination: Optional[PaginationMeta] = Field(None, description="分页元数据(不分页时为null)")


class UpdateUserRoleRequest(BaseModel):
    """更新用户角色请求"""
    role: str = Field(..., description="新角色(admin/user)")


class UpdateUserStatusRequest(BaseModel):
    """更新用户状态请求"""
    is_active: bool = Field(..., description="是否启用")


class SetUserPasswordRequest(BaseModel):
    """设置/重置用户登录密码请求(手机号+密码登录)"""
    password: str = Field(..., min_length=8, max_length=64, description="新密码(8-64位)")


class UpdateUserProfileRequest(BaseModel):
    """更新用户基本信息请求(支持部分更新,仅传需要修改的字段)

    可编辑字段:
    - display_name: 显示名称
    - phone: 手机号
    - email: 邮箱
    - avatar: 头像URL

    注意: username/role/is_active 不在此接口范围,
    username 涉及SSO主键不可变更, role/status 已有独立端点。
    """
    display_name: Optional[str] = Field(None, max_length=64, description="显示名称")
    phone: Optional[str] = Field(None, max_length=20, description="手机号")
    email: Optional[str] = Field(None, max_length=128, description="邮箱")
    avatar: Optional[str] = Field(None, max_length=512, description="头像URL")


class AdminUserSessionsResponse(BaseModel):
    """用户会话列表响应(超管用户管理页查看)

    条目复用会话列表ListSessionItem(单一事实源,与用户自身列表字段口径一致)。
    """
    user_id: str = Field(..., description="目标用户ID")
    sessions: List[ListSessionItem] = Field(default_factory=list, description="该用户的会话列表(最新在前)")
