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

"""会话排队消息 PostgreSQL 仓库实现

并发要点:
1. `claim_next` 用单条 `UPDATE ... WHERE id=(SELECT ... FOR UPDATE SKIP LOCKED)`
   授予唯一执行权, 不依赖 Redis 会话锁。
2. `enqueue` 在同一事务内按 global → user → session 顺序取事务级 advisory lock,
   保证三档上限在多副本并发下不被穿透, 且固定顺序无死锁。
3. `running` 不按时间租约回收: 只有"会话已不在 RUNNING/PENDING 且超过宽限期"
   才判定执行者丢失, 避免长轮次被误回收后重复执行。
"""
from datetime import datetime, timedelta
from typing import Any, List, Optional

from sqlalchemy import and_, exists, func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core.timeutil import utc_now
from app.domain.sessions.models.session_queue import (
    QueuedMessage,
    QueuedMessageStatus,
    QueueLimitExceeded,
    assert_transition,
    position_of as compute_position,
)
from app.infrastructure.persistence.sessions.repositories.session_queue_mapping import (
    ACTIVE_STATUSES, _ACTIVE_VALUES, _BUSY_VALUES, _CANCELABLE_VALUES, _MODEL,
    _QUEUE_COLUMNS, _row_to_domain, _to_domain,
)
from app.infrastructure.persistence.sessions.repositories.session_queue_recovery import SessionQueueRecovery

class DBSessionQueueRepository:
    """基于 PostgreSQL 的排队消息仓储"""

    def __init__(self, db_session: AsyncSession):
        self._session = db_session
        self._recovery = SessionQueueRecovery(db_session)

    async def _acquire_scope_locks(self, session_id: str, user_id: str) -> None:
        """按固定顺序取事务级 advisory lock(global → user → session)"""
        await self._session.execute(text("SET LOCAL lock_timeout = '3000ms'"))
        for key in ("queue:global", f"queue:user:{user_id}", f"queue:session:{session_id}"):
            await self._session.execute(
                text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
                {"key": key},
            )

    async def _count_active(self, **filters: Any) -> int:
        stmt = select(func.count(_MODEL.id)).where(_MODEL.status.in_(_ACTIVE_VALUES))
        for column, value in filters.items():
            stmt = stmt.where(getattr(_MODEL, column) == value)
        return int((await self._session.execute(stmt)).scalar_one() or 0)

    async def enqueue(
            self,
            item: QueuedMessage,
            max_per_session: int,
            max_per_user: int,
            max_total: int,
    ) -> QueuedMessage:
        """将消息加入会话队列

        Args:
            item: 排队消息
            max_per_session: 单会话排队上限
            max_per_user: 单用户排队上限
            max_total: 全局排队上限
        """
        await self._acquire_scope_locks(item.session_id, item.user_id)
        if await self._count_active() >= max_total:
            raise QueueLimitExceeded("global")
        if await self._count_active(user_id=item.user_id) >= max_per_user:
            raise QueueLimitExceeded("user")
        if await self._count_active(session_id=item.session_id) >= max_per_session:
            raise QueueLimitExceeded("session")

        model = _MODEL(
            id=item.id,
            session_id=item.session_id,
            user_id=item.user_id,
            status=QueuedMessageStatus.QUEUED.value,
            payload=item.payload.model_dump(mode="json"),
            attempts=0,
            available_at=item.available_at,
            created_at=item.created_at,
            updated_at=item.updated_at,
        )
        self._session.add(model)
        await self._session.flush()
        # flush 后 seq 由数据库 IDENTITY 生成并回填
        return _to_domain({
            "id": model.id,
            "seq": model.seq,
            "session_id": model.session_id,
            "user_id": model.user_id,
            "status": model.status,
            "payload": model.payload,
            "attempts": model.attempts,
            "available_at": model.available_at,
            "claim_owner": model.claim_owner,
            "claim_expires_at": model.claim_expires_at,
            "last_error": model.last_error,
            "created_at": model.created_at,
            "updated_at": model.updated_at,
            "started_at": model.started_at,
            "finished_at": model.finished_at,
        })

    async def claim_next(
            self, session_id: str, owner: str, lease_seconds: int,
    ) -> Optional[QueuedMessage]:
        """认领会话队首的排队消息

        Args:
            session_id: 会话 ID
            owner: 认领方标识
            lease_seconds: 租约时长（秒）
        """
        now = utc_now()
        await self._session.execute(text("SET LOCAL lock_timeout = '3000ms'"))
        await self._session.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
            {"key": f"queue:claim:{session_id}"},
        )
        head = (
            select(_MODEL.id)
            .where(
                _MODEL.session_id == session_id,
                _MODEL.status == QueuedMessageStatus.QUEUED.value,
            )
            .order_by(_MODEL.seq.asc())
            .limit(1)
            .with_for_update(skip_locked=True)
            .scalar_subquery()
        )
        session_busy = exists().where(
            and_(
                _MODEL.session_id == session_id,
                _MODEL.status.in_(_BUSY_VALUES),
            )
        )
        stmt = (
            update(_MODEL)
            .where(
                _MODEL.id == head,
                _MODEL.available_at <= now,
                ~session_busy,
            )
            .values(
                status=QueuedMessageStatus.CLAIMED.value,
                claim_owner=owner,
                claim_expires_at=now + timedelta(seconds=max(lease_seconds, 1)),
                attempts=_MODEL.attempts + 1,
                updated_at=now,
            )
            .returning(*_QUEUE_COLUMNS)
        )
        row = (await self._session.execute(stmt)).mappings().first()
        return _row_to_domain(row) if row else None

    async def list_dispatchable_sessions(self, limit: int) -> List[str]:
        """列出当前可派发的会话

        Args:
            limit: 返回数量上限
        """
        now = utc_now()
        earlier = aliased(_MODEL)
        busy = aliased(_MODEL)
        stmt = (
            select(_MODEL.session_id)
            .where(
                _MODEL.status == QueuedMessageStatus.QUEUED.value,
                _MODEL.available_at <= now,
                ~exists().where(
                    and_(
                        earlier.session_id == _MODEL.session_id,
                        earlier.status == QueuedMessageStatus.QUEUED.value,
                        earlier.seq < _MODEL.seq,
                    )
                ),
                ~exists().where(
                    and_(
                        busy.session_id == _MODEL.session_id,
                        busy.status.in_(_BUSY_VALUES),
                    )
                ),
            )
            .order_by(_MODEL.seq.asc())
            .limit(limit)
        )
        return list((await self._session.execute(stmt)).scalars().all())

    async def get_by_id(self, item_id: str) -> Optional[QueuedMessage]:
        """按 ID 查询排队消息

        Args:
            item_id: 排队消息 ID
        """
        model = await self._session.get(_MODEL, item_id)
        if model is None:
            return None
        return _to_domain({
            column.name: getattr(model, column.name) for column in _QUEUE_COLUMNS
        })

    async def list_queued(
            self, session_id: str, user_id: str, limit: int = 50,
    ) -> List[QueuedMessage]:
        """列出会话下排队中的消息(FIFO 序)

        Args:
            session_id: 会话 ID
            user_id: 用户 ID
            limit: 返回数量上限
        """
        stmt = (
            select(_MODEL)
            .where(
                _MODEL.session_id == session_id,
                _MODEL.user_id == user_id,
                _MODEL.status.in_(_ACTIVE_VALUES),
            )
            .order_by(_MODEL.seq.asc())
            .limit(max(limit, 1))
        )
        models = (await self._session.execute(stmt)).scalars().all()
        return [
            _to_domain({column.name: getattr(model, column.name) for column in _QUEUE_COLUMNS})
            for model in models
        ]

    async def position_of(self, item_id: str) -> int:
        """查询排队消息在会话队列中的位次(1=下一个执行)

        Args:
            item_id: 排队消息 ID
        """
        target = await self._session.get(_MODEL, item_id)
        if target is None:
            return 1
        before = (
            await self._session.execute(
                select(func.count(_MODEL.id)).where(
                    _MODEL.session_id == target.session_id,
                    _MODEL.status.in_(_ACTIVE_VALUES),
                    _MODEL.seq < target.seq,
                )
            )
        ).scalar_one()
        return compute_position(int(before or 0))

    async def has_pending(self, session_id: str) -> bool:
        """判断会话是否还有待派发的排队消息

        Args:
            session_id: 会话 ID
        """
        stmt = select(
            exists().where(
                _MODEL.session_id == session_id,
                _MODEL.status == QueuedMessageStatus.QUEUED.value,
            )
        )
        return bool((await self._session.execute(stmt)).scalar())

    async def mark_running(self, item_id: str, session_id: str) -> bool:
        """把认领项置为运行中

        Args:
            item_id: 排队消息 ID
            session_id: 会话 ID
        """
        now = utc_now()
        await self._session.execute(text("SET LOCAL lock_timeout = '3000ms'"))
        await self._session.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
            {"key": f"queue:start:{session_id}"},
        )
        other_running = (
            await self._session.execute(
                select(func.count(_MODEL.id)).where(
                    _MODEL.session_id == session_id,
                    _MODEL.status == QueuedMessageStatus.RUNNING.value,
                    _MODEL.id != item_id,
                )
            )
        ).scalar_one()
        if int(other_running or 0) > 0:
            return False
        result = await self._session.execute(
            update(_MODEL)
            .where(
                _MODEL.id == item_id,
                _MODEL.status == QueuedMessageStatus.CLAIMED.value,
            )
            .values(
                status=QueuedMessageStatus.RUNNING.value,
                started_at=now,
                updated_at=now,
                # 长轮次不按时间租约回收; 执行者丢失由"会话是否仍活跃"判定
                claim_expires_at=None,
            )
        )
        return (result.rowcount or 0) > 0

    async def mark_terminal(
            self,
            item_id: str,
            status: QueuedMessageStatus,
            last_error: Optional[str] = None,
    ) -> bool:
        """把排队消息置为终态

        Args:
            item_id: 排队消息 ID
            status: 目标状态
            last_error: 最后一次错误信息
        """
        now = utc_now()
        current = await self._session.get(_MODEL, item_id)
        if current is None:
            return False
        current_status = QueuedMessageStatus(current.status)
        if status not in (QueuedMessageStatus.DONE, QueuedMessageStatus.FAILED):
            raise ValueError(f"mark_terminal only accepts done/failed, got {status.value}")
        if current_status not in ACTIVE_STATUSES:
            return False
        assert_transition(current_status, status)
        result = await self._session.execute(
            update(_MODEL)
            .where(_MODEL.id == item_id, _MODEL.status.in_(_ACTIVE_VALUES))
            .values(
                status=status.value,
                last_error=(last_error or "")[:500] or None,
                finished_at=now,
                updated_at=now,
                claim_owner=None,
                claim_expires_at=None,
            )
        )
        return (result.rowcount or 0) > 0

    async def release_claim(
            self, item_id: str, delay_seconds: int, error: Optional[str] = None,
    ) -> None:
        """把认领项回队并设置退避

        Args:
            item_id: 排队消息 ID
            delay_seconds: 回队延迟秒数
            error: 错误信息
        """
        now = utc_now()
        await self._session.execute(
            update(_MODEL)
            .where(
                _MODEL.id == item_id,
                _MODEL.status.in_(
                    (QueuedMessageStatus.CLAIMED.value, QueuedMessageStatus.RUNNING.value)
                ),
            )
            .values(
                status=QueuedMessageStatus.QUEUED.value,
                claim_owner=None,
                claim_expires_at=None,
                started_at=None,
                available_at=now + timedelta(seconds=max(delay_seconds, 1)),
                last_error=(error or "")[:500] or None,
                updated_at=now,
            )
        )

    async def cancel(self, item_id: str, session_id: str, user_id: str) -> str:
        """取消单条排队消息

        Args:
            item_id: 排队消息 ID
            session_id: 会话 ID
            user_id: 用户 ID
        """
        now = utc_now()
        result = await self._session.execute(
            update(_MODEL)
            .where(
                _MODEL.id == item_id,
                _MODEL.session_id == session_id,
                _MODEL.user_id == user_id,
                _MODEL.status.in_(_CANCELABLE_VALUES),
            )
            .values(
                status=QueuedMessageStatus.CANCELED.value,
                finished_at=now,
                updated_at=now,
                claim_owner=None,
                claim_expires_at=None,
            )
        )
        if (result.rowcount or 0) > 0:
            return "canceled"
        exists = await self._session.execute(
            select(_MODEL.status).where(
                _MODEL.id == item_id,
                _MODEL.session_id == session_id,
                _MODEL.user_id == user_id,
            )
        )
        return "not_cancelable" if exists.scalar_one_or_none() else "not_found"

    async def cancel_session(self, session_id: str) -> int:
        """取消会话下的全部排队消息

        Args:
            session_id: 会话 ID
        """
        now = utc_now()
        result = await self._session.execute(
            update(_MODEL)
            .where(
                _MODEL.session_id == session_id,
                _MODEL.status.in_(_CANCELABLE_VALUES),
            )
            .values(
                status=QueuedMessageStatus.CANCELED.value,
                finished_at=now,
                updated_at=now,
                claim_owner=None,
                claim_expires_at=None,
            )
        )
        return int(result.rowcount or 0)

    async def expire_older_than(self, cutoff: datetime, limit: int = 200) -> List[QueuedMessage]:
        """使超时的排队消息过期。"""
        return await self._recovery.expire_older_than(cutoff, limit)

    async def recover_expired_leases(
            self,
            now: datetime,
            max_attempts: int,
            running_grace_seconds: int = 120,
            limit: int = 200,
    ) -> List[QueuedMessage]:
        """回收租约过期的排队消息。"""
        return await self._recovery.recover_expired_leases(
            now, max_attempts, running_grace_seconds, limit
        )

    async def purge_terminal(self, cutoff: datetime, limit: int = 200) -> int:
        """清理终态排队消息。"""
        return await self._recovery.purge_terminal(cutoff, limit)

    async def active_total(self) -> int:
        """统计活跃排队消息总数
        """
        return await self._count_active()


# 会话状态字面量(避免与领域枚举的字符串值重复散落)
