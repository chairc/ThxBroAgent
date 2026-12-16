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

"""平台授权审计查询路由。

路由前缀: /admin/authz-audit, tags=["管理端-授权审计"]
鉴权: 路由策略 admin.audit.read（平台作用域；超管直通，持码平台管理员可读）。
"""
import logging
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, Query

from app.application.identity.authz_audit_service import AuthzAuditQueryService
from app.bootstrap.wiring.identity import get_authz_audit_query_service
from app.domain.identity.models.user import User
from app.interfaces.http.dependencies import get_current_user
from app.interfaces.schemas import Response
from app.interfaces.schemas.authz_audit import (
    AuthzAuditListResponse,
    to_event_item,
    to_naive_datetime,
    to_pagination,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin", tags=["系统管理"])


@router.get(
    path="/authz-audit",
    response_model=Response[AuthzAuditListResponse],
    summary="平台授权审计",
    description="按时间倒序分页返回平台作用域的授权变更事件；按 admin.audit.read 判定",
)
async def list_authz_audit(
        action: Optional[str] = Query(default=None, description="动作筛选"),
        actor_user_id: Optional[str] = Query(default=None, description="操作者筛选"),
        target_user_id: Optional[str] = Query(default=None, description="目标用户筛选"),
        from_dt: Optional[datetime] = Query(default=None, alias="from", description="起始时间"),
        to_dt: Optional[datetime] = Query(default=None, alias="to", description="结束时间"),
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=50, ge=1, le=200),
        service: AuthzAuditQueryService = Depends(get_authz_audit_query_service),
        current_user: User = Depends(get_current_user),
) -> Response[AuthzAuditListResponse]:
    """查询平台授权审计

    Args:
        action: 动作筛选
        actor_user_id: 操作者筛选
        target_user_id: 目标用户筛选
        from_dt: 起始时间
        to_dt: 结束时间
        page: 页码
        page_size: 每页数量
        service: 审计查询服务
        current_user: 当前用户
    """
    events, total = await service.query(
        operator=current_user,
        action=action,
        actor_user_id=actor_user_id,
        target_user_id=target_user_id,
        start=to_naive_datetime(from_dt),
        end=to_naive_datetime(to_dt),
        offset=(page - 1) * page_size,
        limit=page_size,
    )
    return Response.success(data=AuthzAuditListResponse(
        events=[to_event_item(event) for event in events],
        pagination=to_pagination(page, page_size, total),
    ))
