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

"""管理端角色、权限目录、有效访问与角色授予 DTO。"""
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class AdminRoleItem(BaseModel):
    """角色列表项"""
    role_id: str = Field(..., description="角色ID")
    org_id: Optional[str] = Field(None, description="所属组织(NULL=系统内置)")
    key: str = Field(..., description="角色标识")
    name: str = Field(..., description="角色名称")
    description: str = Field("", description="角色描述")
    is_system: bool = Field(False, description="是否系统内置(只读)")
    scope: str = Field("organization", description="作用域(platform/organization)")
    permission_codes: List[str] = Field(default_factory=list, description="权限码列表")
    assignment_count: int = Field(0, description="被授予次数")


class AdminRoleListResponse(BaseModel):
    """角色列表响应"""
    roles: List[AdminRoleItem] = Field(default_factory=list)


class AdminPermissionItem(BaseModel):
    """权限码目录项"""
    code: str = Field(..., description="权限码")
    resource: str = Field(..., description="资源")
    action: str = Field(..., description="动作")
    category: str = Field(..., description="分类")
    surface: str = Field("", description="作用面：admin / organization / business")
    name: str = Field("", description="名称")
    description: str = Field("", description="说明")
    is_builtin: bool = Field(True, description="是否内置")


class AdminPermissionListResponse(BaseModel):
    """权限码目录响应(按分类分组)"""
    permissions: List[AdminPermissionItem] = Field(default_factory=list)
    categories: Dict[str, List[AdminPermissionItem]] = Field(
        default_factory=dict, description="分类 → 权限码",
    )


class AdminEffectiveRoleItem(BaseModel):
    """有效访问预览中的角色项"""
    role_id: str = Field(..., description="角色ID")
    key: str = Field(..., description="角色标识")
    name: str = Field(..., description="角色名称")
    org_id: Optional[str] = Field(None, description="授予作用域(NULL=平台级)")


class AdminEffectiveEntitlements(BaseModel):
    """有效权益(与权限分区返回)"""
    plan_key: Optional[str] = Field(None, description="生效计划标识")
    plan_name: Optional[str] = Field(None, description="生效计划名称")
    source: str = Field("none", description="生效来源(org/user/default/none)")
    values: Dict[str, Any] = Field(default_factory=dict, description="权益键值表")
    exempt: bool = Field(False, description="是否豁免套餐约束(超管/平台管理员)")


class AdminEffectiveAccessResponse(BaseModel):
    """有效访问预览(只读,不参与鉴权)"""
    user_id: str = Field(..., description="用户ID")
    username: str = Field(..., description="用户名")
    platform_role: str = Field(..., description="平台身份")
    org_id: Optional[str] = Field(None, description="预览作用域组织ID")
    roles: List[AdminEffectiveRoleItem] = Field(default_factory=list)
    permissions: List[str] = Field(default_factory=list, description="有效权限码")
    entitlements: AdminEffectiveEntitlements = Field(
        default_factory=AdminEffectiveEntitlements,
    )


class UpdateUserRolesRequest(BaseModel):
    """全量覆盖用户角色授予请求"""
    org_id: Optional[str] = Field(None, description="组织ID(NULL=平台级)")
    role_ids: List[str] = Field(default_factory=list, description="角色ID列表")


class CreateRoleRequest(BaseModel):
    """新建角色请求（org_id 为空表示平台级角色）"""
    org_id: Optional[str] = Field(None, description="所属组织ID(NULL=平台级角色)")
    key: str = Field(..., min_length=2, max_length=64, description="角色标识")
    name: str = Field(..., min_length=1, max_length=128, description="角色名称")
    description: str = Field("", max_length=1000)
    permission_codes: List[str] = Field(default_factory=list, description="权限码列表")


class UpdateRoleRequest(BaseModel):
    """更新角色请求(部分更新)"""
    name: Optional[str] = Field(None, min_length=1, max_length=128)
    description: Optional[str] = Field(None, max_length=1000)
    permission_codes: Optional[List[str]] = Field(
        None, description="权限码列表(全量覆盖,None=保持不变)",
    )
