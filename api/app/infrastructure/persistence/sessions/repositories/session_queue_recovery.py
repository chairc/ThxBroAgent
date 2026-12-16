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

"""会话排队消息的超时处理、租约恢复与终态清理实现。"""
from datetime import datetime, timedelta
from typing import List

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.timeutil import utc_now
from app.domain.sessions.models.session_queue import QueuedMessage, QueuedMessageStatus, assert_transition, dispatch_backoff_seconds
from app.infrastructure.persistence.sessions.models.session import SessionModel
from app.infrastructure.persistence.sessions.repositories.session_queue_mapping import _MODEL, _QUEUE_COLUMNS, _TERMINAL_VALUES, _to_domain, _row_to_domain

SessionStatusRunning = "running"
SessionStatusPending = "pending"


class SessionQueueRecovery:
    """处理排队消息超时、租约恢复和终态清理。"""

    def __init__(self, db_session: AsyncSession) -> None:
        self._session = db_session

    async def expire_older_than(self, cutoff: datetime, limit: int = 200) -> List[QueuedMessage]:
        """使超时的排队消息过期

        Args:
            cutoff: 时间截止点
            limit: 返回数量上限
        """
        now = utc_now()
        candidates = (
            select(_MODEL.id)
            .where(
                _MODEL.status == QueuedMessageStatus.QUEUED.value,
                _MODEL.created_at < cutoff,
            )
            .order_by(_MODEL.seq.asc())
            .limit(limit)
            .with_for_update(skip_locked=True)
            .scalar_subquery()
        )
        stmt = (
            update(_MODEL)
            .where(_MODEL.id.in_(candidates))
            .values(
                status=QueuedMessageStatus.EXPIRED.value,
                finished_at=now,
                updated_at=now,
            )
            .returning(*_QUEUE_COLUMNS)
        )
        rows = (await self._session.execute(stmt)).mappings().all()
        return [_row_to_domain(row) for row in rows]

    async def recover_expired_leases(
            self,
            now: datetime,
            max_attempts: int,
            running_grace_seconds: int = 120,
            limit: int = 200,
    ) -> List[QueuedMessage]:
        """回收租约过期的排队消息

        Args:
            now: 当前时间
            max_attempts: 最大重试次数
            running_grace_seconds: 运行中状态的宽限期（秒）
            limit: 返回数量上限
        """
        recovered: List[QueuedMessage] = []

        claimed = (
            await self._session.execute(
                select(_MODEL)
                .where(
                    _MODEL.status == QueuedMessageStatus.CLAIMED.value,
                    _MODEL.claim_expires_at.is_not(None),
                    _MODEL.claim_expires_at < now,
                )
                .order_by(_MODEL.seq.asc())
                .limit(limit)
                .with_for_update(skip_locked=True)
            )
        ).scalars().all()
        for model in claimed:
            assert_transition(
                QueuedMessageStatus.CLAIMED,
                QueuedMessageStatus.FAILED if model.attempts >= max_attempts
                else QueuedMessageStatus.QUEUED,
            )
            if model.attempts >= max_attempts:
                model.status = QueuedMessageStatus.FAILED.value
                model.finished_at = now
                model.last_error = "dispatch attempts exhausted"
            else:
                model.status = QueuedMessageStatus.QUEUED.value
                model.available_at = now + timedelta(
                    seconds=dispatch_backoff_seconds(model.attempts)
                )
                model.last_error = "dispatch lease expired"
            model.claim_owner = None
            model.claim_expires_at = None
            model.updated_at = now
            recovered.append(_to_domain({
                column.name: getattr(model, column.name) for column in _QUEUE_COLUMNS
            }))

        grace_cutoff = now - timedelta(seconds=max(running_grace_seconds, 0))
        session_active = (
            select(SessionModel.id)
            .where(
                SessionModel.id == _MODEL.session_id,
                SessionModel.status.in_((SessionStatusRunning, SessionStatusPending)),
            )
            .exists()
        )
        stalled = (
            await self._session.execute(
                select(_MODEL)
                .where(
                    _MODEL.status == QueuedMessageStatus.RUNNING.value,
                    _MODEL.started_at.is_not(None),
                    _MODEL.started_at < grace_cutoff,
                    ~session_active,
                )
                .order_by(_MODEL.seq.asc())
                .limit(limit)
                .with_for_update(skip_locked=True)
            )
        ).scalars().all()
        for model in stalled:
            model.status = QueuedMessageStatus.FAILED.value
            model.finished_at = now
            model.last_error = "executor lost"
            model.updated_at = now
            recovered.append(_to_domain({
                column.name: getattr(model, column.name) for column in _QUEUE_COLUMNS
            }))

        return recovered

    async def purge_terminal(self, cutoff: datetime, limit: int = 200) -> int:
        """清理终态排队消息

        Args:
            cutoff: 时间截止点
            limit: 返回数量上限
        """
        candidates = (
            select(_MODEL.id)
            .where(
                _MODEL.status.in_(_TERMINAL_VALUES),
                _MODEL.finished_at.is_not(None),
                _MODEL.finished_at < cutoff,
            )
            .order_by(_MODEL.seq.asc())
            .limit(limit)
            .scalar_subquery()
        )
        result = await self._session.execute(
            delete(_MODEL).where(_MODEL.id.in_(candidates))
        )
        return int(result.rowcount or 0)
