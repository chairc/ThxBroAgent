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

"""基于 Postgres 的授权审计仓储实现。"""
import logging
from datetime import datetime
from typing import List, Optional, Tuple

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.identity.models.authz_audit import AuthzAuditEvent
from app.domain.identity.repositories.authz_audit_repository import AuthzAuditRepository
from app.infrastructure.persistence.identity.models.authz_audit import AuthzAuditEventModel

logger = logging.getLogger(__name__)


class DBAuthzAuditRepository(AuthzAuditRepository):
    """授权审计数据库仓储"""

    def __init__(self, db_session: AsyncSession) -> None:
        self.db_session = db_session

    async def add(self, event: AuthzAuditEvent) -> None:
        """追加一条审计事件

        Args:
            event: 审计事件
        """
        self.db_session.add(AuthzAuditEventModel(
            id=event.id,
            scope=event.scope,
            org_id=event.org_id,
            actor_user_id=event.actor_user_id,
            actor_role=event.actor_role,
            action=event.action,
            target_type=event.target_type,
            target_id=event.target_id,
            target_user_id=event.target_user_id,
            detail=event.detail,
        ))
        await self.db_session.flush()

    async def list_events(
            self,
            *,
            scope: Optional[str] = None,
            org_id: Optional[str] = None,
            action: Optional[str] = None,
            actor_user_id: Optional[str] = None,
            target_user_id: Optional[str] = None,
            start: Optional[datetime] = None,
            end: Optional[datetime] = None,
            offset: int = 0,
            limit: int = 50,
    ) -> Tuple[List[AuthzAuditEvent], int]:
        """按条件分页查询审计事件

        Args:
            scope: 作用域筛选
            org_id: 组织筛选
            action: 动作筛选
            actor_user_id: 操作者筛选
            target_user_id: 目标用户筛选
            start: 起始时间
            end: 结束时间
            offset: 偏移量
            limit: 返回数量上限

        Returns:
            事件列表与总数
        """
        conditions = []
        if scope is not None:
            conditions.append(AuthzAuditEventModel.scope == scope)
        if org_id is not None:
            conditions.append(AuthzAuditEventModel.org_id == org_id)
        if action is not None:
            conditions.append(AuthzAuditEventModel.action == action)
        if actor_user_id is not None:
            conditions.append(AuthzAuditEventModel.actor_user_id == actor_user_id)
        if target_user_id is not None:
            conditions.append(AuthzAuditEventModel.target_user_id == target_user_id)
        if start is not None:
            conditions.append(AuthzAuditEventModel.occurred_at >= start)
        if end is not None:
            conditions.append(AuthzAuditEventModel.occurred_at <= end)

        total = await self.db_session.scalar(
            select(func.count()).select_from(AuthzAuditEventModel).where(*conditions),
        )
        result = await self.db_session.execute(
            select(AuthzAuditEventModel)
            .where(*conditions)
            .order_by(AuthzAuditEventModel.occurred_at.desc(), AuthzAuditEventModel.id.desc())
            .offset(offset)
            .limit(limit),
        )
        return [row.to_domain() for row in result.scalars().all()], int(total or 0)
