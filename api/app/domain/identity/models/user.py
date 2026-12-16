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

"""用户领域模型"""
import uuid
from datetime import datetime
from enum import Enum
from typing import Any, Dict, Optional

from pydantic import BaseModel, Field


class UserRole(str, Enum):
    """用户角色枚举(三级权限体系)

    SUPER_ADMIN: 超级管理员(不可前台修改,拥有全部权限)
    ADMIN: 平台管理员(管理全平台数据,具体可操作项由权限码决定)
    USER: 普通用户(仅可使用已授权的MCP/A2A)
    """
    SUPER_ADMIN = "super_admin"
    ADMIN = "admin"
    USER = "user"


class User(BaseModel):
    """用户领域模型"""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    username: str = Field(...)
    phone: str = Field(default="")
    # SSO用户hashed_password可选(SSO自动注册用户无密码)
    hashed_password: Optional[str] = Field(default="")
    role: UserRole = Field(default=UserRole.USER)
    is_active: bool = Field(default=True)
    auth_version: int = Field(default=0, ge=0)
    # 授权快照版本：角色/授予/成员变更时由仓储原子递增，仅用于缓存键版本化
    authz_version: int = Field(default=1, ge=1)
    deletion_requested_at: Optional[datetime] = Field(default=None)
    deletion_due_at: Optional[datetime] = Field(default=None)
    # 注销受理前的启用状态，用于恢复期撤销时还原
    deletion_original_active: Optional[bool] = Field(default=None)
    # 到期清理 worker 的领取租约与尝试次数（多副本原子领取与有界重试）
    deletion_cleanup_claimed_at: Optional[datetime] = Field(default=None)
    deletion_cleanup_attempts: int = Field(default=0, ge=0)
    # SSO集成字段: OIDC统一身份认证返回的用户信息
    sso_user_id: Optional[str] = Field(default=None, description="SSO唯一用户标识(issuer#sub)")
    display_name: Optional[str] = Field(default=None, description="用户显示名称(OIDC name)")
    avatar: Optional[str] = Field(default=None, description="用户头像URL(OIDC picture)")
    email: Optional[str] = Field(default=None, description="用户邮箱(OIDC email)")
    # 助理风格与人设设置(JSON): 见 domain/identity/models/assistant_style.py
    assistant_style: Dict[str, Any] = Field(
        default_factory=dict, description="助理风格与人设设置(JSON)",
    )
    # 个人设置中切换的当前组织；为空表示平台作用域
    active_org_id: Optional[str] = Field(
        default=None, description="当前选中的组织 ID(空=平台作用域)",
    )
    updated_at: Optional[datetime] = Field(default=None)
    created_at: Optional[datetime] = Field(default_factory=datetime.now)

    model_config = {"from_attributes": True}
