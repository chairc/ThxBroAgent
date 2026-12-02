#!/usr/bin/env python
# -*- coding: utf-8 -*-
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


ThirdPartyCallbackResult = Union[ThirdPartyLoginResponse, ThirdPartyBindResponse]
