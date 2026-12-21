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
from datetime import datetime
from typing import List, Optional, Tuple

from sqlalchemy import Delete, String, literal, select, delete, update, func, or_, and_, union_all

from app.domain.identity.repositories.account_cleanup_repository import DeletedSessionAssets
from app.infrastructure.persistence.sessions.models.session_event import SessionEventModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.sessions.models.session import Session, SessionStatus
from app.domain.sessions.repositories.session_repository import SessionRepository
from app.infrastructure.persistence.sessions.models.session import SessionModel
from app.infrastructure.persistence.bots.models.bot import BotModel
from app.infrastructure.persistence.sessions.repositories.session_event_repository import SessionEventRepositoryMixin
from app.infrastructure.persistence.sessions.repositories.session_file_repository import SessionFileRepositoryMixin
from app.infrastructure.persistence.sessions.repositories.session_memory_repository import SessionMemoryRepositoryMixin
from app.infrastructure.persistence.sessions.repositories.session_ledger_repository import SessionLedgerRepositoryMixin
from app.infrastructure.persistence.sessions.repositories.session_repository_support import (
    _utc_cutoff,
)

logger = logging.getLogger(__name__)

class DBSessionRepository(
        SessionEventRepositoryMixin,
        SessionFileRepositoryMixin,
        SessionMemoryRepositoryMixin,
        SessionLedgerRepositoryMixin,
        SessionRepository,
):
    """基于Postgres数据库的会话仓库"""

    def __init__(
        self, db_session: AsyncSession, deleted_assets: Optional[DeletedSessionAssets] = None,
    ) -> None:
        """构造函数，完成数据仓库的初始化"""
        self.db_session = db_session
        self._deleted_assets = deleted_assets

    async def save(self, session: Session) -> None:
        """保存会话

        Args:
            session: 参数
        """
        # 1.根据id查询会话是否存在
        stmt = select(SessionModel).where(SessionModel.id == session.id)
        result = await self.db_session.execute(stmt)
        record = result.scalar_one_or_none()

        # 2.如果会话不存在则新建会话
        if not record:
            record = SessionModel.from_domain(session)
            self.db_session.add(record)
            return

        # 3.会话存在则更新会话
        record.update_from_domain(session)

    async def flush(self) -> None:
        """将当前事务内待写入的会话行刷入数据库(U2 成员行外键依赖)"""
        await self.db_session.flush()

    async def get_all(self) -> List[Session]:
        """查询全部会话
        """
        stmt = (
            select(
                SessionModel.id,
                SessionModel.user_id,
                SessionModel.sandbox_id,
                SessionModel.task_id,
                SessionModel.automation_task_id,
                SessionModel.automation_task_type,
                SessionModel.project_id,
                SessionModel.bot_id,
                SessionModel.bot_mode,
                SessionModel.origin,
                SessionModel.title,
                SessionModel.unread_message_count,
                SessionModel.latest_message,
                SessionModel.latest_message_at,
                SessionModel.status,
                SessionModel.updated_at,
                SessionModel.created_at,
            )
            .where(
                or_(
                    and_(
                        SessionModel.latest_message.isnot(None),
                        SessionModel.latest_message != '',
                    ),
                    SessionModel.automation_task_id.isnot(None),
                )
            )
            .order_by(SessionModel.latest_message_at.desc())
        )
        result = await self.db_session.execute(stmt)
        records = result.all()
        return [
            Session(
                id=r.id,
                user_id=r.user_id,
                sandbox_id=r.sandbox_id,
                task_id=r.task_id,
                automation_task_id=r.automation_task_id,
                automation_task_type=r.automation_task_type,
                project_id=r.project_id,
                bot_id=r.bot_id,
                bot_mode=r.bot_mode,
                origin=r.origin,
                title=r.title,
                unread_message_count=r.unread_message_count,
                latest_message=r.latest_message,
                latest_message_at=r.latest_message_at,
                status=r.status,
                updated_at=r.updated_at,
                created_at=r.created_at,
            )
            for r in records
        ]

    async def get_all_by_user(self, user_id: str) -> List[Session]:
        """查询用户的全部会话

        Args:
            user_id: 用户 ID
        """
        stmt = (
            select(
                SessionModel.id,
                SessionModel.user_id,
                SessionModel.sandbox_id,
                SessionModel.task_id,
                SessionModel.automation_task_id,
                SessionModel.automation_task_type,
                SessionModel.project_id,
                SessionModel.bot_id,
                SessionModel.bot_mode,
                SessionModel.origin,
                SessionModel.title,
                SessionModel.unread_message_count,
                SessionModel.latest_message,
                SessionModel.latest_message_at,
                SessionModel.status,
                SessionModel.updated_at,
                SessionModel.created_at,
            )
            .where(
                SessionModel.user_id == user_id,
                # S1: Worker派生会话(parent非空)不在用户会话列表展示
                SessionModel.parent_session_id.is_(None),
                or_(
                    and_(
                        SessionModel.latest_message.isnot(None),
                        SessionModel.latest_message != '',
                    ),
                    SessionModel.automation_task_id.isnot(None),
                ),
            )
            .order_by(SessionModel.latest_message_at.desc())
        )
        result = await self.db_session.execute(stmt)
        records = result.all()
        return [
            Session(
                id=r.id,
                user_id=r.user_id,
                sandbox_id=r.sandbox_id,
                task_id=r.task_id,
                automation_task_id=r.automation_task_id,
                automation_task_type=r.automation_task_type,
                project_id=r.project_id,
                bot_id=r.bot_id,
                bot_mode=r.bot_mode,
                origin=r.origin,
                title=r.title,
                unread_message_count=r.unread_message_count,
                latest_message=r.latest_message,
                latest_message_at=r.latest_message_at,
                status=r.status,
                updated_at=r.updated_at,
                created_at=r.created_at,
            )
            for r in records
        ]

    async def get_by_id(self, session_id: str) -> Optional[Session]:
        """按 ID 查询会话

        Args:
            session_id: 会话 ID
        """
        # 1.根据id查询会话是否存在
        stmt = select(SessionModel).where(SessionModel.id == session_id)
        result = await self.db_session.execute(stmt)
        record = result.scalar_one_or_none()

        # 2.判断会话记录是否存在并返回
        return record.to_domain() if record is not None else None

    async def get_workers_by_parent(self, parent_session_id: str) -> List[Session]:
        """查询父会话派生的 Worker 会话

        Args:
            parent_session_id: 父会话 ID
        """
        stmt = (
            select(
                SessionModel.id,
                SessionModel.title,
                SessionModel.status,
                SessionModel.latest_message,
                SessionModel.latest_message_at,
                SessionModel.created_at,
                SessionModel.parent_session_id,
            )
            .where(SessionModel.parent_session_id == parent_session_id)
            .order_by(SessionModel.created_at.asc())
        )
        result = await self.db_session.execute(stmt)
        return [
            Session(
                id=r.id, title=r.title, status=r.status,
                latest_message=r.latest_message,
                latest_message_at=r.latest_message_at,
                created_at=r.created_at,
                parent_session_id=r.parent_session_id,
            )
            for r in result.all()
        ]

    async def get_branch_session_ids(
            self, session_id: str, user_id: Optional[str] = None,
    ) -> List[str]:
        """查询会话所属分支家族的全部会话 ID（含自身）

        分支家族按派生关系无向连通分量计算：
        - 分叉边：``forked_from_session_id``（源会话、兄弟分支、下游分叉）
        - Worker 派生边：``parent_session_id``（子任务会话）
        user_id 非空时仅遍历该用户的会话边（派生会话继承属主），避免全表扫描。

        Args:
            session_id: 会话 ID
            user_id: 会话属主 ID（可选，用于收敛遍历范围）

        Returns:
            分支家族会话 ID 列表（含自身，去重排序）
        """
        if not session_id:
            return []
        edge_conditions = [SessionModel.forked_from_session_id.is_not(None)]
        parent_conditions = [SessionModel.parent_session_id.is_not(None)]
        if user_id:
            edge_conditions.append(SessionModel.user_id == user_id)
            parent_conditions.append(SessionModel.user_id == user_id)
        edges = union_all(
            select(
                SessionModel.forked_from_session_id.label("src"),
                SessionModel.id.label("dst"),
            ).where(*edge_conditions),
            select(
                SessionModel.parent_session_id.label("src"),
                SessionModel.id.label("dst"),
            ).where(*parent_conditions),
        ).cte("session_branch_edges")
        bidirectional = union_all(
            select(edges.c.src, edges.c.dst),
            select(edges.c.dst.label("src"), edges.c.src.label("dst")),
        ).cte("session_branch_bidirectional")
        branch = select(literal(session_id, type_=String(255)).label("id")).cte(
            "session_branch_tree", recursive=True,
        )
        branch = branch.union(
            select(bidirectional.c.dst).where(bidirectional.c.src == branch.c.id)
        )
        stmt = select(branch.c.id)
        result = await self.db_session.execute(stmt)
        return sorted({str(row[0]) for row in result.all() if row[0]})

    async def exists_by_sandbox_id(self, sandbox_id: str) -> bool:
        """判断沙箱是否已绑定会话

        Args:
            sandbox_id: 沙箱 ID
        """
        if not sandbox_id:
            return False
        stmt = (
            select(func.count())
            .select_from(SessionModel)
            .where(SessionModel.sandbox_id == sandbox_id)
        )
        result = await self.db_session.execute(stmt)
        return (result.scalar() or 0) > 0

    async def list_sandbox_bindings(self, limit: int = 500) -> List[Tuple[str, str]]:
        """列出沙箱与会话的绑定关系

        Args:
            limit: 返回数量上限
        """
        stmt = (
            select(SessionModel.id, SessionModel.sandbox_id)
            .where(SessionModel.sandbox_id.isnot(None))
            .order_by(SessionModel.latest_message_at.desc().nullslast())
            .limit(limit)
        )
        result = await self.db_session.execute(stmt)
        return [(row.id, row.sandbox_id) for row in result.all() if row.sandbox_id]

    async def count_created_since_for_user(self, user_id: str, since: datetime) -> int:
        """统计用户在指定时间之后创建的会话数

        Args:
            user_id: 用户 ID
            since: 统计起始时间
        """
        stmt = select(func.count(SessionModel.id)).where(
            SessionModel.user_id == user_id,
            SessionModel.created_at >= since,
        )
        result = await self.db_session.execute(stmt)
        return int(result.scalar() or 0)

    async def count_orphan_bot_bindings(self) -> int:
        """统计绑定了已不存在 Bot 的会话数(孤儿资产报告)"""
        stmt = select(func.count(SessionModel.id)).where(
            SessionModel.bot_id.is_not(None),
            SessionModel.bot_id.not_in(select(BotModel.id)),
        )
        result = await self.db_session.execute(stmt)
        return int(result.scalar() or 0)

    async def list_orphan_bot_binding_sample(
            self, limit: int = 20,
    ) -> List[Tuple[str, str]]:
        """抽样查询无归属 Bot 绑定的会话

        Args:
            limit: 返回数量上限
        """
        stmt = (
            select(SessionModel.id, SessionModel.bot_id)
            .where(
                SessionModel.bot_id.is_not(None),
                SessionModel.bot_id.not_in(select(BotModel.id)),
            )
            .order_by(SessionModel.created_at.asc())
            .limit(limit)
        )
        rows = (await self.db_session.execute(stmt)).all()
        return [(session_id, bot_id) for session_id, bot_id in rows]

    async def count_active_by_user(self, user_id: str) -> int:
        """统计用户的活跃会话数

        Args:
            user_id: 用户 ID
        """
        active_statuses = (
            SessionStatus.PENDING,
            SessionStatus.RUNNING,
        )
        stmt = (
            select(func.count(SessionModel.id))
            .where(
                SessionModel.user_id == user_id,
                SessionModel.status.in_(active_statuses),
                # S1: Worker派生会话不占用户活跃会话配额
                SessionModel.parent_session_id.is_(None),
            )
        )
        result = await self.db_session.execute(stmt)
        return int(result.scalar() or 0)

    async def _delete_sessions(self, stmt: Delete) -> int:
        """用实际删除的行清理事件，避免查询与删除之间的并发偏差"""
        result = await self.db_session.execute(stmt.returning(
            SessionModel.id, SessionModel.user_id, SessionModel.files,
        ))
        rows = result.all()
        if not rows:
            return 0
        session_ids = []
        by_owner: dict[str, set[str]] = {}
        for session_id, user_id, files in rows:
            session_ids.append(session_id)
            if user_id and files:
                by_owner.setdefault(user_id, set()).update(
                    str(item["id"]) for item in files if isinstance(item, dict) and item.get("id")
                )
        if self._deleted_assets is not None:
            for owner, file_ids in by_owner.items():
                await self._deleted_assets.remember(owner, file_ids)
        await self.db_session.execute(
            delete(SessionEventModel).where(SessionEventModel.session_id.in_(session_ids))
        )
        return len(rows)

    async def delete_by_id(self, session_id: str) -> None:
        """删除指定会话及其事件"""
        await self._delete_sessions(delete(SessionModel).where(SessionModel.id == session_id))

    async def delete_empty_sessions(self, user_id: str, older_than_seconds: int = 120) -> int:
        """删除空会话

        Args:
            user_id: 用户 ID
            older_than_seconds: 早于该秒数的记录才处理
        """
        threshold = _utc_cutoff(older_than_seconds)
        stmt = delete(SessionModel).where(
            SessionModel.user_id == user_id,
            SessionModel.automation_task_id.is_(None),
            or_(
                SessionModel.latest_message.is_(None),
                SessionModel.latest_message == '',
            ),
            SessionModel.created_at < threshold,
        )
        return await self._delete_sessions(stmt)

    async def get_by_automation_task_id(self, automation_task_id: str) -> List[Session]:
        """按自动化任务 ID 查询会话

        Args:
            automation_task_id: 自动化任务 ID
        """
        stmt = (
            select(
                SessionModel.id,
                SessionModel.user_id,
                SessionModel.sandbox_id,
                SessionModel.task_id,
                SessionModel.automation_task_id,
                SessionModel.automation_task_type,
                SessionModel.project_id,
                SessionModel.bot_id,
                SessionModel.bot_mode,
                SessionModel.origin,
                SessionModel.title,
                SessionModel.unread_message_count,
                SessionModel.latest_message,
                SessionModel.latest_message_at,
                SessionModel.status,
                SessionModel.updated_at,
                SessionModel.created_at,
            )
            .where(SessionModel.automation_task_id == automation_task_id)
            .order_by(SessionModel.latest_message_at.desc())
        )
        result = await self.db_session.execute(stmt)
        records = result.all()
        return [
            Session(
                id=r.id,
                user_id=r.user_id,
                sandbox_id=r.sandbox_id,
                task_id=r.task_id,
                automation_task_id=r.automation_task_id,
                automation_task_type=r.automation_task_type,
                project_id=r.project_id,
                bot_id=r.bot_id,
                bot_mode=r.bot_mode,
                origin=r.origin,
                title=r.title,
                unread_message_count=r.unread_message_count,
                latest_message=r.latest_message,
                latest_message_at=r.latest_message_at,
                status=r.status,
                updated_at=r.updated_at,
                created_at=r.created_at,
            )
            for r in records
        ]

    async def delete_by_automation_task_id(self, automation_task_id: str) -> int:
        """按自动化任务 ID 删除会话

        Args:
            automation_task_id: 自动化任务 ID
        """
        stmt = delete(SessionModel).where(
            SessionModel.automation_task_id == automation_task_id
        )
        return await self._delete_sessions(stmt)

    async def update_title(self, session_id: str, title: str) -> None:
        """更新会话标题

        Args:
            session_id: 会话 ID
            title: 新标题
        """
        # 1.构建更新语句并执行
        stmt = (
            update(SessionModel)
            .where(SessionModel.id == session_id)
            .values(title=title)
        )
        result = await self.db_session.execute(stmt)

        # 2.检查是否更新成功
        if result.rowcount == 0:
            raise ValueError(f"会话[{session_id}]不存在，请核实后重试")

    async def update_project_id(self, session_id: str, project_id: Optional[str]) -> None:
        """更新会话所属项目

        Args:
            session_id: 会话 ID
            project_id: 项目 ID
        """
        stmt = (
            update(SessionModel)
            .where(SessionModel.id == session_id)
            .values(project_id=project_id)
        )
        result = await self.db_session.execute(stmt)
        if result.rowcount == 0:
            raise ValueError(f"会话[{session_id}]不存在，请核实后重试")

    async def remove_project_from_sessions(self, project_id: str) -> int:
        """解除项目与会话的关联

        Args:
            project_id: 项目 ID
        """
        stmt = (
            update(SessionModel)
            .where(SessionModel.project_id == project_id)
            .values(project_id=None)
        )
        result = await self.db_session.execute(stmt)
        return result.rowcount

    async def update_latest_message(self, session_id: str, message: str, timestamp: datetime) -> None:
        """更新会话的最新消息与时间

        Args:
            session_id: 会话 ID
            message: 最新消息文本
            timestamp: 消息时间
        """
        # 1.构建更新语句并执行
        stmt = (
            update(SessionModel)
            .where(SessionModel.id == session_id)
            .values(
                latest_message=message,
                latest_message_at=timestamp,
            )
        )
        result = await self.db_session.execute(stmt)

        # 2.检查是否更新成功
        if result.rowcount == 0:
            raise ValueError(f"会话[{session_id}]不存在，请核实后重试")

    async def update_status(self, session_id: str, status: SessionStatus) -> None:
        """更新会话状态

        Args:
            session_id: 会话 ID
            status: 目标状态
        """
        # 1.构建更新语句并执行
        stmt = (
            update(SessionModel)
            .where(SessionModel.id == session_id)
            .values(status=status.value)
        )
        result = await self.db_session.execute(stmt)

        # 2.检查是否更新成功
        if result.rowcount == 0:
            raise ValueError(f"会话[{session_id}]不存在，请核实后重试")

    async def get_stale_sessions(
        self, statuses: List[SessionStatus], older_than_seconds: int
    ) -> List[Session]:
        """查询超时未更新的会话

        Args:
            statuses: 目标状态列表
            older_than_seconds: 早于该秒数的记录才处理
        """
        threshold = _utc_cutoff(older_than_seconds)
        status_values = [s.value for s in statuses]
        stmt = (
            select(SessionModel)
            .where(
                and_(
                    SessionModel.status.in_(status_values),
                    SessionModel.updated_at < threshold,
                )
            )
            .order_by(SessionModel.updated_at.asc())
        )
        result = await self.db_session.execute(stmt)
        records = result.scalars().all()
        return [record.to_domain() for record in records]

    async def update_unread_message_count(self, session_id: str, count: int) -> None:
        """设置会话未读消息数

        Args:
            session_id: 会话 ID
            count: 未读消息数
        """
        # 1.构建更新语句并执行
        stmt = (
            update(SessionModel)
            .where(SessionModel.id == session_id)
            .values(unread_message_count=count)
        )
        result = await self.db_session.execute(stmt)

        # 2.检查是否更新成功
        if result.rowcount == 0:
            raise ValueError(f"会话[{session_id}]不存在，请核实后重试")

    async def increment_unread_message_count(self, session_id: str) -> None:
        """递增会话未读消息数

        Args:
            session_id: 会话 ID
        """
        # 1.构建新增未读消息数语句并更新
        stmt = (
            update(SessionModel)
            .where(SessionModel.id == session_id)
            .values(
                unread_message_count=func.coalesce(SessionModel.unread_message_count, 0) + 1,
            )
        )
        result = await self.db_session.execute(stmt)

        # 2.检查是否更新成功
        if result.rowcount == 0:
            raise ValueError(f"会话[{session_id}]不存在，请核实后重试")

    async def decrement_unread_message_count(self, session_id: str) -> None:
        """递减会话未读消息数

        Args:
            session_id: 会话 ID
        """
        # 1.构建新增未读消息数语句并更新
        stmt = (
            update(SessionModel)
            .where(SessionModel.id == session_id)
            .values(
                # 2.核心逻辑：GREATEST((当前值-1), 0)避免出现负数
                unread_message_count=func.greatest(
                    func.coalesce(SessionModel.unread_message_count, 0) - 1,
                    0
                )
            )
        )
        result = await self.db_session.execute(stmt)

        # 3.检查是否更新成功
        if result.rowcount == 0:
            raise ValueError(f"会话[{session_id}]不存在，请核实后重试")

