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

"""第三方登录与绑定请求/响应 Schema"""
from typing import List, Optional, Union

from pydantic import BaseModel, Field

from app.domain.app_config.models.app_config import AuthConfig


class ThirdPartyProviderItem(BaseModel):
    """登录页可用的第三方平台"""

    code: str = Field(..., description="平台标识")
    display_name: str = Field(..., description="展示名称")
    icon_url: Optional[str] = Field(None, description="图标地址")


class LoginMethodsResponse(AuthConfig):
    """登录方式响应（在既有登录方式上追加可选第三方列表）"""

    third_party: Optional[List[ThirdPartyProviderItem]] = Field(
        default=None, description="已启用的第三方平台；能力关闭时省略",
    )


class ThirdPartyAuthorizeResponse(BaseModel):
    """发起第三方授权的响应"""

    authorize_url: str = Field(..., description="平台授权页地址")
    callback_url: str = Field(..., description="固定回调地址")


class ThirdPartyCallbackRequest(BaseModel):
    """第三方回调请求（由前端 /callback 页面上报）"""

    code: str = Field(..., min_length=1, description="平台授权码")
    state: str = Field(..., min_length=1, description="服务端签发的一次性状态")


class ThirdPartyLoginResponse(BaseModel):
    """登录意图回调结果"""

    access_token: str = Field(..., description="访问令牌")
    refresh_token: str = Field(..., description="刷新令牌")
    token_type: str = Field(default="bearer", description="令牌类型")
    user_id: str = Field(..., description="用户ID")
    username: str = Field(..., description="用户名")
    role: str = Field(..., description="用户角色")
    display_name: Optional[str] = Field(None, description="显示名称")
    avatar: Optional[str] = Field(None, description="头像URL")
    bound: bool = Field(default=True, description="是否已建立绑定")


class ThirdPartyBindResponse(BaseModel):
    """绑定意图回调结果（不签发令牌）"""

    bound: bool = Field(default=True, description="是否已建立绑定")
    provider_code: str = Field(..., description="平台标识")
    subject_masked: str = Field(..., description="脱敏后的平台主体")


class ThirdPartyRegistrationRequiredResponse(BaseModel):
    """首次登录但需先验证联系方式的响应（不签发令牌、不建号）"""

    registration_required: bool = Field(default=True, description="是否需要完成联系方式验证")
    pending_token: str = Field(..., description="一次性待注册凭据")
    contact_requirement: str = Field(..., description="要求验证的联系方式策略")
    expires_in: int = Field(..., description="凭据有效期（秒）")


class ThirdPartyRegistrationChallengeRequest(BaseModel):
    """第三方补验证联系方式的验证码请求"""

    pending_token: str = Field(..., min_length=1, description="一次性待注册凭据")
    channel: str = Field(default="email", description="联系方式渠道，当前仅 email")
    address: str = Field(..., min_length=1, description="目标邮箱")


class ThirdPartyCompleteRegistrationRequest(BaseModel):
    """第三方首次注册补验证并建号请求"""

    pending_token: str = Field(..., min_length=1, description="一次性待注册凭据")
    challenge_id: str = Field(..., min_length=1, description="验证码挑战 ID")
    address: str = Field(..., min_length=1, description="验证邮箱")
    verification_code: str = Field(..., min_length=1, description="验证码")
    username: str = Field(..., min_length=1, max_length=200, description="用户名")
    password: str = Field(..., min_length=8, description="登录密码")


class ThirdPartyBindingItem(BaseModel):
    """用户已关联的第三方账号"""

    id: str = Field(..., description="绑定主键")
    provider_code: str = Field(..., description="平台标识")
    display_name: str = Field(..., description="平台展示名称")
    icon_url: Optional[str] = Field(None, description="平台图标")
    username: Optional[str] = Field(None, description="平台昵称")
    avatar: Optional[str] = Field(None, description="平台头像")
    bound_at: Optional[str] = Field(None, description="绑定时间")
    last_login_at: Optional[str] = Field(None, description="最近登录时间")
    subject_masked: str = Field(..., description="脱敏后的平台主体")


class ThirdPartyBindingsResponse(BaseModel):
    """绑定列表响应"""

    bindings: List[ThirdPartyBindingItem] = Field(default_factory=list)


class ThirdPartyUnbindResponse(BaseModel):
    """解绑响应"""

    removed: bool = Field(..., description="是否已解除绑定")


ThirdPartyCallbackResult = Union[
    ThirdPartyLoginResponse,
    ThirdPartyBindResponse,
    ThirdPartyRegistrationRequiredResponse,
]
