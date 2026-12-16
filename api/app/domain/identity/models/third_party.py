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

"""第三方账号登录与绑定领域模型。

定义第三方平台配置、归一化后的外部资料、用户与第三方的绑定关系，
以及授权意图枚举；不依赖任何 HTTP、ORM 或具体平台 SDK 类型。
"""
import uuid
from datetime import datetime
from enum import Enum
from typing import Any, Dict, Optional

from pydantic import BaseModel, Field

# 第三方主体的统一类型标识
SUBJECT_TYPE_PROVIDER = "provider_subject"
SUBJECT_TYPE_OPENID = "openid"
SUBJECT_TYPE_UNIONID = "unionid"


class ThirdPartyIntent(str, Enum):
    """第三方授权意图

    LOGIN: 未登录发起，命中或创建本地账号并签发 JWT
    BIND: 已登录发起，仅把第三方主体绑定到当前用户
    """

    LOGIN = "login"
    BIND = "bind"


class IdentityProvider(BaseModel):
    """第三方平台配置

    `client_secret` 在应用层始终为明文，加解密只在仓储边界完成；
    该字段不参与任何接口响应序列化。
    """

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    code: str = Field(..., description="平台标识，如 github / wechat")
    display_name: str = Field(..., description="登录页展示名称")
    enabled: bool = Field(default=False, description="是否允许新登录与新绑定")
    sort_order: int = Field(default=0, description="登录页展示顺序")
    icon_url: Optional[str] = Field(default=None, description="登录按钮图标地址")
    client_id: str = Field(default="", description="平台分配的 ClientID")
    client_secret: Optional[str] = Field(
        default=None, exclude=True, description="平台分配的 ClientSecret 明文",
    )
    created_at: Optional[datetime] = Field(default=None)
    updated_at: Optional[datetime] = Field(default=None)


class OAuthTokenResult(BaseModel):
    """平台令牌交换结果

    `extra` 承载平台附加参数（如微信 openid），应用层不解读平台语义。
    """

    access_token: str = Field(..., description="平台访问令牌")
    extra: Dict[str, Any] = Field(default_factory=dict, description="平台附加参数")


class ExternalProfile(BaseModel):
    """第三方返回并归一化后的用户资料"""

    provider_code: str = Field(..., description="平台标识")
    subject: str = Field(..., description="平台侧唯一主体，如 GitHub id / 微信 openid")
    subject_type: str = Field(
        default=SUBJECT_TYPE_PROVIDER,
        description="主体类型：provider_subject / openid / unionid",
    )
    username: Optional[str] = Field(default=None, description="平台昵称或登录名")
    email: Optional[str] = Field(default=None, description="平台邮箱")
    avatar: Optional[str] = Field(default=None, description="平台头像地址")
    raw_profile: Dict[str, Any] = Field(
        default_factory=dict, description="脱敏后的原始资料，用于排障",
    )


class UserIdentity(BaseModel):
    """用户与第三方主体的绑定关系"""

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str = Field(..., description="本地用户 ID")
    provider_code: str = Field(..., description="平台标识")
    subject: str = Field(..., description="平台侧唯一主体")
    subject_type: str = Field(default=SUBJECT_TYPE_PROVIDER)
    username: Optional[str] = Field(default=None)
    email: Optional[str] = Field(default=None)
    avatar: Optional[str] = Field(default=None)
    raw_profile: Dict[str, Any] = Field(default_factory=dict)
    bound_at: Optional[datetime] = Field(default=None)
    last_login_at: Optional[datetime] = Field(default=None)
