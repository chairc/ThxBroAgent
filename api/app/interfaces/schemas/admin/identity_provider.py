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

"""管理端第三方登录平台配置 Schema"""
from typing import List, Optional

from pydantic import BaseModel, Field


class IdentityProviderItem(BaseModel):
    """平台配置视图（不含 secret 明文）"""

    id: str = Field(..., description="配置主键")
    code: str = Field(..., description="平台标识")
    display_name: str = Field(..., description="展示名称")
    enabled: bool = Field(..., description="是否启用")
    sort_order: int = Field(..., description="展示顺序")
    icon_url: Optional[str] = Field(None, description="图标地址")
    client_id: str = Field(..., description="平台 ClientID")
    has_secret: bool = Field(..., description="是否已配置 ClientSecret")
    created_at: Optional[str] = Field(None, description="创建时间")
    updated_at: Optional[str] = Field(None, description="更新时间")


class ListIdentityProvidersResponse(BaseModel):
    """平台配置列表响应"""

    providers: List[IdentityProviderItem] = Field(default_factory=list)
    has_secret: bool = Field(default=False, description="是否至少有一个平台已配置 secret")


class CreateIdentityProviderRequest(BaseModel):
    """新建平台配置请求"""

    code: str = Field(..., min_length=1, max_length=32, description="平台标识，如 github / wechat")
    display_name: str = Field(..., min_length=1, max_length=64, description="展示名称")
    enabled: bool = Field(default=False, description="是否启用")
    sort_order: int = Field(default=0, ge=0, description="展示顺序")
    icon_url: Optional[str] = Field(default=None, max_length=512, description="图标地址")
    client_id: str = Field(..., min_length=1, max_length=255, description="平台 ClientID")
    client_secret: str = Field(..., min_length=1, max_length=512, description="平台 ClientSecret（只写不读）")


class UpdateIdentityProviderRequest(BaseModel):
    """更新平台配置请求（secret 为空表示保持原值）"""

    display_name: str = Field(..., min_length=1, max_length=64, description="展示名称")
    enabled: bool = Field(default=False, description="是否启用")
    sort_order: int = Field(default=0, ge=0, description="展示顺序")
    icon_url: Optional[str] = Field(default=None, max_length=512, description="图标地址")
    client_id: str = Field(..., min_length=1, max_length=255, description="平台 ClientID")
    client_secret: Optional[str] = Field(default=None, max_length=512, description="新 ClientSecret（留空保持原值）")


class DeleteIdentityProviderResponse(BaseModel):
    """删除平台配置响应"""

    deleted: bool = Field(..., description="是否已删除")


class TestIdentityProviderResponse(BaseModel):
    """连通性测试响应"""

    reachable: bool = Field(..., description="授权端点是否可达")
    latency_ms: Optional[int] = Field(None, description="请求耗时（毫秒）")
    message: str = Field(..., description="结果说明")
