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

"""授权审计查询的请求 / 响应模型（平台与组织控制台共用）。"""
from datetime import datetime
from typing import Any, List, Optional

from pydantic import BaseModel, Field


class AuthzAuditPagination(BaseModel):
    """审计分页元数据"""

    page: int = Field(..., description="当前页码(从1开始)")
    page_size: int = Field(..., description="每页数量")
    total: int = Field(..., description="总记录数")
    total_pages: int = Field(..., description="总页数")


class AuthzAuditEventItem(BaseModel):
    """单条授权审计事件"""

    id: str = Field(..., description="事件 ID")
    scope: str = Field(..., description="作用域 platform / organization")
    org_id: Optional[str] = Field(None, description="组织 ID")
    actor_user_id: str = Field(..., description="操作者用户 ID")
    actor_role: str = Field(..., description="操作者平台身份")
    action: str = Field(..., description="动作")
    target_type: str = Field(..., description="目标类型")
    target_id: Optional[str] = Field(None, description="目标 ID")
    target_user_id: Optional[str] = Field(None, description="目标用户 ID")
    detail: dict = Field(default_factory=dict, description="脱敏变更摘要")
    occurred_at: Optional[str] = Field(None, description="发生时间")


class AuthzAuditListResponse(BaseModel):
    """授权审计查询结果"""

    events: List[AuthzAuditEventItem] = Field(default_factory=list)
    pagination: AuthzAuditPagination


def to_event_item(event: Any) -> AuthzAuditEventItem:
    """领域审计事件 → 响应项

    Args:
        event: 审计领域事件
    """
    data = event.model_dump()
    data["occurred_at"] = event.occurred_at.isoformat() if event.occurred_at else None
    return AuthzAuditEventItem(**data)


def to_pagination(page: int, page_size: int, total: int) -> AuthzAuditPagination:
    """构造分页元数据

    Args:
        page: 页码
        page_size: 每页数量
        total: 总记录数
    """
    return AuthzAuditPagination(
        page=page,
        page_size=page_size,
        total=total,
        total_pages=(total + page_size - 1) // page_size,
    )


def to_naive_datetime(value: Optional[datetime]) -> Optional[datetime]:
    """把带时区时间归一为库内无时区时间

    Args:
        value: 查询时间
    """
    if value is None:
        return None
    return value.astimezone().replace(tzinfo=None) if value.tzinfo else value
