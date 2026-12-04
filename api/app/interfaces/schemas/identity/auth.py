#!/usr/bin/env python
# -*- coding: utf-8 -*-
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
    """Request a verification challenge for a registration channel."""

    channel: str = Field(..., pattern="^(phone|email)$")
    address: str = Field(..., min_length=3, max_length=254)
    region: Optional[str] = Field(default=None, min_length=2, max_length=2)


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


class UserResponse(BaseModel):
    """用户信息响应"""
    user_id: str = Field(..., description="用户ID")
    username: str = Field(..., description="用户名")
    phone: str = Field(default="", description="手机号")
    role: str = Field(..., description="用户角色")
    is_active: bool = Field(..., description="是否激活")
    managed_mcp_server: Optional[str] = Field(None, description="平台管理员绑定的平台MCP服务名(仅admin角色)")
    display_name: Optional[str] = Field(None, description="显示名称")
    avatar: Optional[str] = Field(None, description="头像URL")
    email: Optional[str] = Field(None, description="邮箱")
    created_at: Optional[str] = Field(None, description="创建时间")
