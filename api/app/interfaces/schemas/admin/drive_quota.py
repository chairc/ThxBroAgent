#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""管理端资料库配额 Schema。"""
from typing import List

from pydantic import BaseModel, Field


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
