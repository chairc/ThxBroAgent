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

"""订阅计划与订阅领域模型

计划只承载权益（配额与能力上限），不承载权限码；
订阅主体可为用户或组织，组织订阅优先于用户订阅。
"""
import uuid
from datetime import datetime
from enum import Enum
from typing import Any, Dict, Optional

from pydantic import BaseModel, Field


class SubscriptionSubjectType(str, Enum):
    """订阅主体类型"""

    USER = "user"
    ORG = "org"


class SubscriptionStatus(str, Enum):
    """订阅状态"""

    ACTIVE = "active"
    TRIALING = "trialing"
    CANCELED = "canceled"


class EntitlementValueType(str, Enum):
    """权益值类型"""

    INT = "int"
    BOOL = "bool"
    STRING = "string"


class PlanEntitlement(BaseModel):
    """单条计划权益"""

    key: str
    value_type: EntitlementValueType = EntitlementValueType.INT
    value: Any = None
    description: str = ""

    model_config = {"from_attributes": True}


class Plan(BaseModel):
    """订阅计划领域模型（含权益集合）"""

    key: str
    name: str
    rank: int = 0
    description: str = ""
    is_default: bool = False
    is_public: bool = True
    status: str = "active"
    scope: str = "both"
    entitlements: Dict[str, Any] = Field(default_factory=dict)
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class Subscription(BaseModel):
    """订阅领域模型"""

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    subject_type: SubscriptionSubjectType
    subject_id: str
    plan_key: str
    status: SubscriptionStatus = SubscriptionStatus.ACTIVE
    started_at: Optional[datetime] = None
    current_period_end: Optional[datetime] = None
    created_by: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    model_config = {"from_attributes": True}
