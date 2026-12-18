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

"""认证请求/响应Schema"""
from typing import List, Optional

from pydantic import BaseModel, Field


class SSOCallbackRequest(BaseModel):
    """SSO回调请求(前端将 OIDC 授权码发送到后端)"""
    code: str = Field(..., description="OIDC授权码")
    state: Optional[str] = Field(None, description="OIDC登录状态(OIDC模式下必填,用于防CSRF与一次性校验)")
    redirect_uri: Optional[str] = Field(None, description="已忽略: 回调地址以服务端 state 绑定值为准")


class PasswordLoginRequest(BaseModel):
    """手机号+密码登录请求"""
    phone: str = Field(..., min_length=1, max_length=20, description="手机号")
    password: str = Field(..., min_length=1, max_length=128, description="登录密码")


class RegistrationMethod(BaseModel):
    """登录页可以展示的注册渠道"""

    code: str = Field(..., description="注册渠道标识")
    display_name: str = Field(..., description="注册渠道名称")


class RegistrationMethodsResponse(BaseModel):
    """公开注册能力；不包含邮箱、短信或其他供应商配置"""

    enabled: bool = Field(default=False, description="是否至少有一个可用注册渠道")
    methods: List[RegistrationMethod] = Field(default_factory=list)
    third_party_contact_requirement: str = Field(default="none")


class RegistrationChallengeRequest(BaseModel):
    """Request an email verification challenge for registration."""

    channel: str = Field(..., pattern="^email$")
    address: str = Field(..., min_length=3, max_length=254)


class RegistrationChallengeResponse(BaseModel):
    """Challenge metadata that does not reveal the verification code."""

    challenge_id: str
    expires_in: int
    resend_after: int


class RegistrationRequest(BaseModel):
    """Complete a registration challenge and create a standard user account."""

    challenge_id: str = Field(..., min_length=1, max_length=64)
    address: str = Field(..., min_length=3, max_length=254)
    verification_code: str = Field(..., min_length=6, max_length=8)
    username: str = Field(..., min_length=1, max_length=64)
    password: str = Field(..., min_length=8, max_length=128)
    phone: str = Field(default="", max_length=20, description="手机号（可选，全局唯一）")


class EmailLoginRequest(BaseModel):
    """Sign in with a verified email contact and password."""

    email: str = Field(..., min_length=3, max_length=254)
    password: str = Field(..., min_length=1, max_length=128)


class SSOLoginResponse(BaseModel):
    """SSO登录响应"""
    access_token: str = Field(..., description="访问令牌")
    refresh_token: str = Field(..., description="刷新令牌")
    token_type: str = Field(default="bearer", description="令牌类型")
    user_id: str = Field(..., description="用户ID")
    username: str = Field(..., description="用户名")
    role: str = Field(..., description="用户角色")
    display_name: Optional[str] = Field(None, description="显示名称")
    avatar: Optional[str] = Field(None, description="头像URL")


class SSOConfigResponse(BaseModel):
    """SSO配置响应(供前端获取OIDC授权页URL和登出URL)"""
    authorize_url: str = Field(..., description="OIDC授权页URL")
    callback_url: str = Field(..., description="SSO回调地址")
    logout_url: str = Field(..., description="IdP登出页URL(清除IdP服务端会话,可能为空)")


class RefreshTokenRequest(BaseModel):
    """刷新令牌请求"""
    refresh_token: str = Field(..., description="刷新令牌")


class RefreshTokenResponse(BaseModel):
    """刷新令牌响应"""
    access_token: str = Field(..., description="新的访问令牌")
    refresh_token: str = Field(..., description="新的刷新令牌")
    token_type: str = Field(default="bearer", description="令牌类型")


class UserOrganizationRoleResponse(BaseModel):
    """用户在某组织内的角色摘要"""

    role_id: str = Field(..., description="角色ID")
    key: str = Field(..., description="角色标识")
    name: str = Field(..., description="角色名称")


class UserOrganizationAccessResponse(BaseModel):
    """用户已加入组织的访问摘要"""

    org_id: str = Field(..., description="组织ID")
    name: str = Field(..., description="组织名称")
    slug: str = Field(..., description="组织标识")
    status: str = Field(..., description="组织状态")
    roles: List[UserOrganizationRoleResponse] = Field(default_factory=list)
    permissions: List[str] = Field(default_factory=list, description="组织作用域有效权限码")
    is_owner: bool = Field(False, description="是否为组织所有者")
    is_manager: bool = Field(False, description="是否可管理该组织(owner/admin)")


class UserAccessResponse(BaseModel):
    """用户访问摘要（平台权限码 + 组织列表）"""

    permissions: List[str] = Field(default_factory=list, description="平台作用域有效权限码")
    organizations: List[UserOrganizationAccessResponse] = Field(default_factory=list)
    active_org_id: Optional[str] = Field(None, description="当前选中的组织ID")


class SetActiveOrganizationRequest(BaseModel):
    """切换当前组织请求"""

    org_id: Optional[str] = Field(None, description="目标组织ID(NULL=平台作用域)")


class UserResponse(BaseModel):
    """用户信息响应"""
    user_id: str = Field(..., description="用户ID")
    username: str = Field(..., description="用户名")
    phone: str = Field(default="", description="手机号")
    role: str = Field(..., description="用户角色")
    is_active: bool = Field(..., description="是否激活")
    display_name: Optional[str] = Field(None, description="显示名称")
    avatar: Optional[str] = Field(None, description="头像URL")
    email: Optional[str] = Field(None, description="邮箱")
    created_at: Optional[str] = Field(None, description="创建时间")
    permissions: List[str] = Field(default_factory=list, description="平台作用域有效权限码")
    organizations: List[UserOrganizationAccessResponse] = Field(
        default_factory=list, description="已加入组织摘要",
    )
    active_org_id: Optional[str] = Field(None, description="当前选中的组织ID")
