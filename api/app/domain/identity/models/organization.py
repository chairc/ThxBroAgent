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

"""组织领域模型

组织是权限边界：成员身份与组织内角色授予分开建模，
成员表只回答"是否属于"，角色授予见 models/role.py。
"""
import uuid
from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class OrganizationStatus(str, Enum):
    """组织状态"""

    ACTIVE = "active"
    ARCHIVED = "archived"


class OrganizationMemberStatus(str, Enum):
    """组织成员状态"""

    ACTIVE = "active"
    SUSPENDED = "suspended"


class Organization(BaseModel):
    """组织领域模型"""

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    slug: str
    name: str
    description: str = ""
    owner_user_id: str
    status: OrganizationStatus = OrganizationStatus.ACTIVE
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class OrganizationMember(BaseModel):
    """组织成员领域模型"""

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    org_id: str
    user_id: str
    status: OrganizationMemberStatus = OrganizationMemberStatus.ACTIVE
    invited_by: Optional[str] = None
    joined_at: Optional[datetime] = None

    model_config = {"from_attributes": True}
