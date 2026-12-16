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

"""授权审计领域模型。

审计事件 append-only：只记录"谁在什么作用域对哪个目标做了什么"，
不保存联系方式、密钥或对象内容等敏感数据。
"""
import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field

SCOPE_PLATFORM = "platform"
SCOPE_ORGANIZATION = "organization"


class AuthzAuditEvent(BaseModel):
    """单条授权审计事件"""

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    scope: str = Field(..., description="作用域 platform / organization")
    org_id: Optional[str] = Field(None, description="组织 ID（平台作用域为空）")
    actor_user_id: str = Field(..., description="操作者用户 ID")
    actor_role: str = Field(..., description="操作者平台身份")
    action: str = Field(..., description="动作（role.create / role.update / grant.update 等）")
    target_type: str = Field(..., description="目标类型 role / user / member / organization")
    target_id: Optional[str] = Field(None, description="目标 ID")
    target_user_id: Optional[str] = Field(None, description="目标用户 ID")
    detail: dict = Field(default_factory=dict, description="脱敏后的变更摘要")
    occurred_at: Optional[datetime] = Field(None, description="发生时间")

    model_config = {"from_attributes": True}
