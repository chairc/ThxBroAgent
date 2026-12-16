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

"""会话仓储 DB 实现。

实现会话与事件的分页查询、状态更新与并发安全写入。
"""
import logging
from typing import Any, Dict, List

from sqlalchemy import select, func, or_, and_

from app.domain.sessions.models.session import ACTIVE_SESSION_STATUSES
from app.infrastructure.persistence.sessions.models.session import SessionModel

logger = logging.getLogger(__name__)

# 同路径文件历史版本保留上限(upsert_file): 防长会话反复改写同一文件
# 导致session.files JSONB无限膨胀;超出按追加顺序(时间序)淘汰最旧版本

class SessionLedgerRepositoryMixin:
    """会话仓储的ledger职责。"""

    async def get_ledger_rows(self, user_id: str, limit: int = 60) -> List[Dict[str, Any]]:
        """查询任务账本的轻量投影

        Args:
            user_id: 用户 ID
            limit: 仅限制历史记录数量，活跃会话不参与截断
        """
        projection = (
            select(
                SessionModel.id,
                SessionModel.title,
                SessionModel.status,
                SessionModel.latest_message,
                SessionModel.latest_message_at,
                SessionModel.wait_reason,
                SessionModel.failure_summary,
                SessionModel.updated_at,
                SessionModel.project_id,
                SessionModel.bot_id,
                SessionModel.automation_task_id,
                SessionModel.forked_from_session_id,
                SessionModel.unread_message_count,
                func.jsonb_array_length(SessionModel.files).label("file_count"),
            )
            .where(
                SessionModel.user_id == user_id,
                SessionModel.parent_session_id.is_(None),
                or_(
                    and_(
                        SessionModel.latest_message.isnot(None),
                        SessionModel.latest_message != '',
                    ),
                    SessionModel.automation_task_id.isnot(None),
                ),
            )
        )
        # 在同一条语句中取两个互斥集合，避免查询间状态切换导致重复或漏记。
        active = SessionModel.status.in_(ACTIVE_SESSION_STATUSES)
        history = (
            projection.where(~active)
            .order_by(SessionModel.latest_message_at.desc().nulls_last(), SessionModel.updated_at.desc())
            .limit(max(1, min(limit, 200)))
            .subquery()
        )
        rows = projection.where(active).union_all(select(history)).subquery()
        stmt = select(rows).order_by(rows.c.latest_message_at.desc().nulls_last(), rows.c.updated_at.desc())
        result = await self.db_session.execute(stmt)
        return [
            {
                "session_id": row.id,
                "title": row.title or "",
                "status": row.status or "",
                "latest_message": row.latest_message or "",
                "latest_message_at": row.latest_message_at,
                "wait_reason": row.wait_reason or "",
                "failure_summary": row.failure_summary or "",
                "updated_at": row.updated_at,
                "project_id": row.project_id,
                "bot_id": row.bot_id,
                "automation_task_id": row.automation_task_id,
                "forked_from_session_id": row.forked_from_session_id,
                "unread_message_count": row.unread_message_count or 0,
                "file_count": row.file_count or 0,
            }
            for row in result.all()
        ]

    async def get_worker_ledger_rows(
            self, user_id: str, parent_ids: List[str],
    ) -> List[Dict[str, Any]]:
        """查询 Worker 任务账本投影

        Args:
            user_id: 用户 ID
            parent_ids: 父会话 ID 列表
        """
        if not parent_ids:
            return []
        # 单次扫描上限: 每个父任务最多 50 条、全局不超过 600, 防止无界查询
        limit = max(1, min(600, len(parent_ids) * 50))
        stmt = (
            select(
                SessionModel.id,
                SessionModel.parent_session_id,
                SessionModel.title,
                SessionModel.status,
                SessionModel.latest_message,
                SessionModel.latest_message_at,
                SessionModel.created_at,
                SessionModel.updated_at,
            )
            .where(
                SessionModel.user_id == user_id,
                SessionModel.parent_session_id.in_(parent_ids),
            )
            .order_by(
                SessionModel.parent_session_id.asc(),
                SessionModel.created_at.asc(),
            )
            .limit(limit)
        )
        result = await self.db_session.execute(stmt)
        return [
            {
                "session_id": row.id,
                "parent_session_id": row.parent_session_id,
                "title": row.title or "",
                "status": row.status or "",
                "latest_message": row.latest_message or "",
                "latest_message_at": row.latest_message_at,
                "created_at": row.created_at,
                "updated_at": row.updated_at,
            }
            for row in result.all()
        ]

