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

"""管理端资料库配额 Schema。"""
from typing import List, Optional

from pydantic import BaseModel, Field

from app.application.admin.models import PaginationMeta


class AdminDriveUserQuotaItem(BaseModel):
    """用户云空间用量与配额"""
    user_id: str = Field(..., description="用户 ID")
    username: str = Field(default="", description="用户名")
    phone: str = Field(default="", description="手机号")
    email: str = Field(default="", description="邮箱")
    used_bytes: int = Field(default=0, description="已用字节数")
    quota_bytes: int = Field(default=0, description="配额字节数(0=不限)")
    file_count: int = Field(default=0, description="文件数量")


class AdminDriveUserQuotaListResponse(BaseModel):
    """用户配额列表响应"""
    users: List[AdminDriveUserQuotaItem] = Field(default_factory=list)
    pagination: Optional[PaginationMeta] = Field(None, description="分页元数据(仅分页查询返回)")


class AdminDriveQuotaUpdateRequest(BaseModel):
    """设置单用户配额请求"""
    quota_bytes: int = Field(..., ge=0, description="配额字节数(0=不限)")


class AdminDriveQuotaUpdateResponse(BaseModel):
    """设置单用户配额响应"""
    user_id: str = Field(..., description="用户 ID")
    quota_bytes: int = Field(default=0, description="配额字节数(0=不限)")


class AdminDriveRecomputeResponse(BaseModel):
    """重算用量响应"""
    user_id: str = Field(..., description="用户 ID")
    used_bytes: int = Field(default=0, description="重算后的已用字节数")


class AdminDriveDefaultQuotaResponse(BaseModel):
    """全局默认配额响应"""
    quota_bytes: Optional[int] = Field(
        default=None,
        description="默认配额字节数；null 表示未设置覆盖，回退到配置文件",
    )


class AdminDriveDefaultQuotaUpdateRequest(BaseModel):
    """设置全局默认配额请求(空值表示清除覆盖，回退到配置文件)"""
    quota_bytes: Optional[int] = Field(
        default=None,
        ge=0,
        description="默认配额字节数(0=不限)；null 表示清除覆盖",
    )
