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

"""角色与角色授予领域模型

角色 = 权限码集合；`UserRoleAssignment` 表示"某用户在某作用域拥有某角色"，
`org_id` 为空表示平台级授予，非空表示组织内授予。
"""
import uuid
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class Role(BaseModel):
    """角色领域模型（含权限码集合）"""

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    org_id: Optional[str] = None
    key: str
    name: str
    description: str = ""
    is_system: bool = False
    # 作用域: platform=平台身份角色(users.role 的可读记录), organization=组织角色/模板
    scope: str = "organization"
    permission_codes: List[str] = Field(default_factory=list)
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class UserRoleGrant(BaseModel):
    """用户角色授予记录"""

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    role_id: str
    org_id: Optional[str] = None
    granted_by: Optional[str] = None
    granted_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class UserRoleAssignment(BaseModel):
    """用户角色授予 + 角色详情（查询聚合结果）"""

    role: Role
    org_id: Optional[str] = None
    granted_at: Optional[datetime] = None
