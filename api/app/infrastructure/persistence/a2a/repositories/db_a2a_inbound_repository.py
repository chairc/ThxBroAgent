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

"""A2A 入站 PostgreSQL 仓库实现（U5）

并发与幂等的实现要点：
1. `acquire_bot_lock`：`pg_advisory_xact_lock(hashtextextended('a2a:<bot_id>', 0))`
   是事务级互斥锁，同一 Bot 的“查幂等键 → 计数 → 插入”被数据库真正串行化；
   先 `SET LOCAL lock_timeout` 避免异常事务把请求无限挂起。
2. `insert_task`：`ON CONFLICT (bot_id, client_id, client_message_id) DO NOTHING
   RETURNING ...`；唯一约束只做数据面兜底，不作为并发控制手段。
3. 所有状态迁移都是条件 UPDATE（`WHERE status IN (...)`），终态不可被覆盖。
"""
import logging
from datetime import datetime
from typing import Any, Dict, List, Optional, Sequence, Tuple

from sqlalchemy import and_, case, delete, func, or_, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.a2a.models.a2a_inbound import (
    A2AInboundClient,
    A2AInboundClientStatus,
    A2AInboundScheme,
    A2AInboundTask,
    A2AInboundTaskStatus,
    ACTIVE_TASK_STATUSES,
    TERMINAL_TASK_STATUSES,
)
from app.infrastructure.persistence.a2a.models.a2a_inbound import (
    A2AInboundClientModel,
    A2AInboundTaskModel,
)
from app.infrastructure.persistence.bots.models.bot import BotModel

logger = logging.getLogger(__name__)

_TASK_COLUMNS = tuple(A2AInboundTaskModel.__table__.columns)


def _to_client(model: A2AInboundClientModel) -> A2AInboundClient:
    return A2AInboundClient(
        id=model.id,
        bot_id=model.bot_id,
        name=model.name or "",
        scheme=A2AInboundScheme(model.scheme),
        key_id=model.key_id,
        status=A2AInboundClientStatus(model.status),
        created_by=model.created_by or "",
        created_at=model.created_at,
        revoked_at=model.revoked_at,
        last_used_at=model.last_used_at,
    )


def _as_dict(row: Any) -> Dict[str, Any]:
    """统一行来源：RowMapping / dict / ORM 实例

    ORM 实例不可被 dict() 转换（TypeError: not iterable），
    必须按 `__table__.columns` 逐列取值，否则查询路径会直接 500。
    """
    if isinstance(row, dict):
        return row
    table = getattr(row, "__table__", None)
    if table is not None:
        return {column.name: getattr(row, column.name) for column in table.columns}
    return dict(row)


def _to_task(row: Any) -> A2AInboundTask:
    """行/映射 -> 领域任务"""
    data = _as_dict(row)
    return A2AInboundTask(
        id=data["id"],
        bot_id=data["bot_id"],
        bot_version_id=data.get("bot_version_id"),
        client_id=data["client_id"],
        client_message_id=data["client_message_id"],
        session_id=data.get("session_id"),
        status=A2AInboundTaskStatus(data["status"]),
        request=data.get("request") or {},
        result_text=data.get("result_text"),
        error_code=data.get("error_code"),
        error_message=data.get("error_message"),
        timeout_seconds=data.get("timeout_seconds") or 300,
        created_at=data.get("created_at"),
        started_at=data.get("started_at"),
        finished_at=data.get("finished_at"),
        claimed_by=data.get("claimed_by"),
        lease_expires_at=data.get("lease_expires_at"),
    )


class DBA2AInboundRepository:
    """基于 PostgreSQL 的入站凭证与任务仓库"""

    def __init__(self, db_session: AsyncSession) -> None:
        self._session = db_session

    # ==================== 凭证 ====================

    async def create_client(self, values: Dict[str, Any]) -> None:
        """创建入站客户端

        Args:
            values: 字段键值对
        """
        self._session.add(A2AInboundClientModel(**values))
        await self._session.flush()

    async def get_client_by_key_id(self, key_id: str) -> Optional[A2AInboundClient]:
        """按 Key ID 查询入站客户端

        Args:
            key_id: 密钥 ID
        """
        stmt = select(A2AInboundClientModel).where(
            A2AInboundClientModel.key_id == key_id,
        )
        model = (await self._session.execute(stmt)).scalar_one_or_none()
        return _to_client(model) if model else None

    async def get_client(self, client_id: str) -> Optional[A2AInboundClient]:
        """查询入站客户端

        Args:
            client_id: 客户端 ID
        """
        model = await self._session.get(A2AInboundClientModel, client_id)
        return _to_client(model) if model else None

    async def get_secret_hash(self, client_id: str) -> str:
        """读取密钥哈希

        Args:
            client_id: 客户端 ID
        """
        stmt = select(A2AInboundClientModel.secret_hash).where(
            A2AInboundClientModel.id == client_id,
        )
        return str((await self._session.execute(stmt)).scalar_one_or_none() or "")

    async def list_clients(self, bot_id: str) -> List[A2AInboundClient]:
        """列出入站客户端

        Args:
            bot_id: Bot ID
        """
        stmt = (
            select(A2AInboundClientModel)
            .where(A2AInboundClientModel.bot_id == bot_id)
            .order_by(A2AInboundClientModel.created_at.desc())
        )
        models = (await self._session.execute(stmt)).scalars().all()
        return [_to_client(model) for model in models]

    async def impact_by_owner(
            self,
            owner_user_id: str,
            active_since: datetime,
    ) -> Dict[str, Any]:
        """统计归属方的资产影响面

        Args:
            owner_user_id: 归属用户 ID
            active_since: 参数
        """
        stmt = (
            select(
                func.count(A2AInboundClientModel.id),
                func.count(case(
                    (
                        A2AInboundClientModel.last_used_at >= active_since,
                        A2AInboundClientModel.id,
                    ),
                )),
                func.max(A2AInboundClientModel.last_used_at),
            )
            .select_from(A2AInboundClientModel)
            .join(BotModel, BotModel.id == A2AInboundClientModel.bot_id)
            .where(
                BotModel.owner_user_id == owner_user_id,
                A2AInboundClientModel.revoked_at.is_(None),
            )
        )
        total, active_last_30d, last_used_at_max = (
            await self._session.execute(stmt)
        ).one()
        return {
            "total": int(total or 0),
            "active_last_30d": int(active_last_30d or 0),
            "last_used_at_max": last_used_at_max,
        }

    async def revoke_client(
            self,
            bot_id: str,
            client_id: str,
            revoked_at: datetime,
    ) -> bool:
        """吊销入站客户端

        Args:
            bot_id: Bot ID
            client_id: 客户端 ID
            revoked_at: 参数
        """
        stmt = (
            update(A2AInboundClientModel)
            .where(
                A2AInboundClientModel.id == client_id,
                A2AInboundClientModel.bot_id == bot_id,
                A2AInboundClientModel.status == A2AInboundClientStatus.ACTIVE.value,
            )
            .values(
                status=A2AInboundClientStatus.REVOKED.value,
                revoked_at=revoked_at,
            )
        )
        result = await self._session.execute(stmt)
        return bool(result.rowcount)

    async def revoke_active_by_bot_owner(
            self,
            owner_user_id: str,
            revoked_at: datetime,
    ) -> int:
        """吊销 Bot 归属方的活跃凭证

        Args:
            owner_user_id: 归属用户 ID
            revoked_at: 参数
        """
        bot_ids = select(BotModel.id).where(BotModel.owner_user_id == owner_user_id)
        result = await self._session.execute(
            update(A2AInboundClientModel)
            .where(
                A2AInboundClientModel.bot_id.in_(bot_ids),
                A2AInboundClientModel.revoked_at.is_(None),
            )
            .values(
                status=A2AInboundClientStatus.REVOKED.value,
                revoked_at=revoked_at,
            )
        )
        await self._session.flush()
        return int(result.rowcount or 0)

    async def count_by_bot_owner_grouped(
            self,
            active_since: datetime,
    ) -> List[Tuple[str, int, int]]:
        """按 Bot 归属分组统计

        Args:
            active_since: 参数
        """
        stmt = (
            select(
                BotModel.owner_user_id,
                func.count(A2AInboundClientModel.id),
                func.count(case(
                    (
                        A2AInboundClientModel.last_used_at >= active_since,
                        A2AInboundClientModel.id,
                    ),
                )),
            )
            .select_from(A2AInboundClientModel)
            .join(BotModel, BotModel.id == A2AInboundClientModel.bot_id)
            .where(
                BotModel.owner_user_id.is_not(None),
                A2AInboundClientModel.revoked_at.is_(None),
            )
            .group_by(BotModel.owner_user_id)
        )
        rows = (await self._session.execute(stmt)).all()
        return [
            (owner, int(total), int(active))
            for owner, total, active in rows
        ]

    async def touch_client(self, client_id: str, used_at: datetime) -> None:
        """更新客户端最近使用时间

        Args:
            client_id: 客户端 ID
            used_at: 参数
        """
        await self._session.execute(
            update(A2AInboundClientModel)
            .where(A2AInboundClientModel.id == client_id)
            .values(last_used_at=used_at)
        )

    # ==================== 任务 ====================

    async def acquire_bot_lock(self, bot_id: str, timeout_ms: int = 3000) -> None:
        """获取 Bot 级排他锁

        Args:
            bot_id: Bot ID
            timeout_ms: 参数
        """
        # SET LOCAL 的取值不支持绑定参数，timeout_ms 为内部整数常量
        await self._session.execute(
            text(f"SET LOCAL lock_timeout = '{int(timeout_ms)}ms'")
        )
        await self._session.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
            {"key": f"a2a:{bot_id}"},
        )

    async def get_task(self, task_id: str) -> Optional[A2AInboundTask]:
        """查询任务

        Args:
            task_id: 任务 ID
        """
        model = await self._session.get(A2AInboundTaskModel, task_id)
        return _to_task(model) if model else None

    async def get_task_by_idempotency(
            self,
            bot_id: str,
            client_id: str,
            client_message_id: str,
    ) -> Optional[A2AInboundTask]:
        """按幂等键查询任务

        Args:
            bot_id: Bot ID
            client_id: 客户端 ID
            client_message_id: 参数
        """
        stmt = select(A2AInboundTaskModel).where(
            A2AInboundTaskModel.bot_id == bot_id,
            A2AInboundTaskModel.client_id == client_id,
            A2AInboundTaskModel.client_message_id == client_message_id,
        )
        model = (await self._session.execute(stmt)).scalar_one_or_none()
        return _to_task(model) if model else None

    async def insert_task(
            self,
            values: Dict[str, Any],
    ) -> Tuple[Optional[A2AInboundTask], bool]:
        """写入任务记录

        Args:
            values: 字段键值对
        """
        stmt = (
            pg_insert(A2AInboundTaskModel)
            .values(**values)
            .on_conflict_do_nothing(
                constraint="uq_a2a_inbound_tasks_idempotency",
            )
            .returning(*_TASK_COLUMNS)
        )
        row = (await self._session.execute(stmt)).mappings().first()
        if row is None:
            return None, False
        return _to_task(dict(row)), True

    async def count_active_tasks(self, bot_id: str) -> int:
        """统计活跃任务数

        Args:
            bot_id: Bot ID
        """
        stmt = select(func.count()).select_from(A2AInboundTaskModel).where(
            A2AInboundTaskModel.bot_id == bot_id,
            A2AInboundTaskModel.status.in_(
                [status.value for status in ACTIVE_TASK_STATUSES]
            ),
        )
        return int((await self._session.execute(stmt)).scalar_one() or 0)

    async def claim_task(
            self,
            task_id: str,
            worker_id: str,
            claimed_at: datetime,
            lease_expires_at: datetime,
    ) -> Optional[A2AInboundTask]:
        """认领任务

        Args:
            task_id: 任务 ID
            worker_id: 参数
            claimed_at: 参数
            lease_expires_at: 参数
        """
        stmt = (
            update(A2AInboundTaskModel)
            .where(
                A2AInboundTaskModel.id == task_id,
                or_(
                    A2AInboundTaskModel.status
                    == A2AInboundTaskStatus.QUEUED.value,
                    and_(
                        A2AInboundTaskModel.status
                        == A2AInboundTaskStatus.RUNNING.value,
                        or_(
                            A2AInboundTaskModel.lease_expires_at.is_(None),
                            A2AInboundTaskModel.lease_expires_at < claimed_at,
                        ),
                    ),
                ),
            )
            .values(
                status=A2AInboundTaskStatus.RUNNING.value,
                claimed_by=worker_id,
                lease_expires_at=lease_expires_at,
                started_at=func.coalesce(
                    A2AInboundTaskModel.started_at, claimed_at,
                ),
            )
            .returning(*_TASK_COLUMNS)
        )
        row = (await self._session.execute(stmt)).mappings().first()
        return _to_task(dict(row)) if row else None

    async def renew_lease(
            self,
            task_id: str,
            worker_id: str,
            lease_expires_at: datetime,
    ) -> bool:
        """续期租约

        Args:
            task_id: 任务 ID
            worker_id: 参数
            lease_expires_at: 参数
        """
        stmt = (
            update(A2AInboundTaskModel)
            .where(
                A2AInboundTaskModel.id == task_id,
                A2AInboundTaskModel.status
                == A2AInboundTaskStatus.RUNNING.value,
                A2AInboundTaskModel.claimed_by == worker_id,
            )
            .values(lease_expires_at=lease_expires_at)
        )
        result = await self._session.execute(stmt)
        return bool(result.rowcount)

    async def list_reclaimable(
            self,
            now: datetime,
            limit: int = 50,
    ) -> List[str]:
        """列出可回收记录

        Args:
            now: 当前时间
            limit: 返回数量上限
        """
        stmt = (
            select(A2AInboundTaskModel.id)
            .where(
                or_(
                    A2AInboundTaskModel.status
                    == A2AInboundTaskStatus.QUEUED.value,
                    and_(
                        A2AInboundTaskModel.status
                        == A2AInboundTaskStatus.RUNNING.value,
                        or_(
                            A2AInboundTaskModel.lease_expires_at.is_(None),
                            A2AInboundTaskModel.lease_expires_at < now,
                        ),
                    ),
                ),
            )
            .order_by(A2AInboundTaskModel.created_at.asc())
            .limit(limit)
        )
        rows = (await self._session.execute(stmt)).scalars().all()
        return [str(row) for row in rows]

    async def set_task_session(self, task_id: str, session_id: str) -> None:
        """设置任务与会话的绑定

        Args:
            task_id: 任务 ID
            session_id: 会话 ID
        """
        await self._session.execute(
            update(A2AInboundTaskModel)
            .where(
                A2AInboundTaskModel.id == task_id,
                A2AInboundTaskModel.status
                == A2AInboundTaskStatus.RUNNING.value,
            )
            .values(session_id=session_id)
        )

    async def finish_task(
            self,
            task_id: str,
            to_status: str,
            finished_at: datetime,
            result_text: Optional[str] = None,
            error_code: Optional[str] = None,
            error_message: Optional[str] = None,
            from_statuses: Sequence[str] = ("running",),
            claimed_by: Optional[str] = None,
    ) -> bool:
        """结束任务

        Args:
            task_id: 任务 ID
            to_status: 参数
            finished_at: 参数
            result_text: 参数
            error_code: 参数
            error_message: 参数
            from_statuses: 参数
            claimed_by: 参数
        """
        values: Dict[str, Any] = {
            "status": to_status,
            "finished_at": finished_at,
            # 终态后释放租约，避免残留租约让任务看起来仍可接管
            "lease_expires_at": None,
        }
        if result_text is not None:
            values["result_text"] = result_text
        if error_code is not None:
            values["error_code"] = error_code
        if error_message is not None:
            values["error_message"] = error_message
        conditions = [
            A2AInboundTaskModel.id == task_id,
            A2AInboundTaskModel.status.in_(list(from_statuses)),
        ]
        if claimed_by is not None:
            # 只有当前租约持有者才能写终态；被接管后旧执行者不得覆盖结果
            conditions.append(A2AInboundTaskModel.claimed_by == claimed_by)
        stmt = (
            update(A2AInboundTaskModel)
            .where(*conditions)
            .values(**values)
        )
        result = await self._session.execute(stmt)
        return bool(result.rowcount)

    async def purge_terminal_tasks(self, before: datetime) -> int:
        """清理终态任务

        Args:
            before: 参数
        """
        stmt = delete(A2AInboundTaskModel).where(
            A2AInboundTaskModel.status.in_(
                [status.value for status in TERMINAL_TASK_STATUSES]
            ),
            A2AInboundTaskModel.created_at < before,
        )
        result = await self._session.execute(stmt)
        return int(result.rowcount or 0)

    async def expire_overdue_tasks(
            self,
            created_before: datetime,
            finished_at: datetime,
            error_code: str,
            error_message: str,
    ) -> int:
        """使逾期任务过期

        Args:
            created_before: 参数
            finished_at: 参数
            error_code: 参数
            error_message: 参数
        """
        stmt = (
            update(A2AInboundTaskModel)
            .where(
                A2AInboundTaskModel.status.in_(
                    [status.value for status in ACTIVE_TASK_STATUSES]
                ),
                A2AInboundTaskModel.created_at < created_before,
            )
            .values(
                status=A2AInboundTaskStatus.TIMED_OUT.value,
                finished_at=finished_at,
                lease_expires_at=None,
                error_code=error_code,
                error_message=error_message,
            )
        )
        result = await self._session.execute(stmt)
        return int(result.rowcount or 0)
