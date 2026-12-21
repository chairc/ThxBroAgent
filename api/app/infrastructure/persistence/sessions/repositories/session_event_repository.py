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
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import select, update, func, cast, and_
from sqlalchemy.dialects.postgresql import JSONB

from app.domain.sessions.models.event import BaseEvent
from app.domain.sessions.models.session import Session
from app.core.features import is_ledger_signals_enabled
from app.domain.agents.context.turn_signals import derive_turn_signals
from app.infrastructure.db_sanitize import sanitize_for_postgres
from app.infrastructure.persistence.sessions.models.session import SessionModel
from app.infrastructure.persistence.sessions.models.session_event import SessionEventModel
from app.core.config import get_settings

logger = logging.getLogger(__name__)

# 同路径文件历史版本保留上限(upsert_file): 防长会话反复改写同一文件
# 导致session.files JSONB无限膨胀;超出按追加顺序(时间序)淘汰最旧版本
from app.infrastructure.persistence.sessions.repositories.session_repository_support import (
    _EVENT_ADAPTER, _build_event_search_vector, _parse_event_created_at,
    _slim_tool_result_payload,
)

class SessionEventRepositoryMixin:
    """会话仓储的event职责。"""

    async def get_recent_dialog_messages(
        self, session_id: str, limit: int = 200,
    ) -> List[Dict[str, Any]]:
        """读取最近的对话消息

        Args:
            session_id: 会话 ID
            limit: 返回数量上限
        """
        stmt = (
            select(SessionEventModel.event)
            .where(SessionEventModel.session_id == session_id)
            .order_by(SessionEventModel.id.desc())
            .limit(limit)
        )
        result = await self.db_session.execute(stmt)
        rows = result.scalars().all()
        return [event for event in reversed(rows) if isinstance(event, dict)]

    async def get_events_after(
        self, session_id: str, last_event_id: str, limit: int, fallback_limit: int,
    ) -> Optional[Tuple[List[BaseEvent], bool]]:
        """流式读取: 按游标增量查询 session_events 行表(T2.1)

        相比原jsonb整列读取+内存定位切片,行表游标读:
        - 仅传输新增行(WHERE id > cursor),无整列IO与反序列化
        - 索引命中(session_id,id),O(logN)定位
        - 开关关闭/行表异常时回退jsonb路径(迁移期安全网)

        Returns:
            None: 会话不存在
            (events, found): found=True表示last_event_id命中,events为其后limit条;
                found=False表示未命中,events为最近fallback_limit条(可能为空列表)
        """
        if get_settings().session_events_table_read_enabled:
            result = await self._get_events_after_by_cursor(
                session_id, last_event_id, limit, fallback_limit,
            )
            if result is not None:
                return result
            # 行表无该会话记录(如迁移前创建的空事件会话)且会话存在性未知,
            # 继续走jsonb路径判定会话存在性与兜底语义
        return await self._get_events_after_from_jsonb(
            session_id, last_event_id, limit, fallback_limit,
        )

    async def _get_events_after_by_cursor(
        self, session_id: str, last_event_id: str, limit: int, fallback_limit: int,
    ) -> Optional[Tuple[List[BaseEvent], bool]]:
        """行表游标读: 先按event_id定位游标位点,再增量取行

        语义与jsonb路径完全对齐:
        - last_event_id命中 → 其后limit条, found=True
        - last_event_id缺失/未命中 → 最近fallback_limit条, found=False

        Returns:
            None: 会话不存在或行表无该会话记录(交由调用方回退jsonb路径)
        """
        # 1.会话存在性以sessions表为准(行表无记录≠会话不存在)
        exists_stmt = select(func.count(SessionModel.id)).where(
            SessionModel.id == session_id,
        )
        if not (await self.db_session.execute(exists_stmt)).scalar():
            return None  # 会话不存在,交由jsonb路径返回None统一语义

        # 2.定位游标位点(事件id字符串→行表自增id);缺失即视为未命中(fallback语义)
        cursor: Optional[int] = None
        if last_event_id:
            cursor_stmt = select(SessionEventModel.id).where(
                SessionEventModel.session_id == session_id,
                SessionEventModel.event_id == last_event_id,
            )
            cursor = (await self.db_session.execute(cursor_stmt)).scalar_one_or_none()

        # 3.构建查询: 命中→其后limit条升序; 未命中→最近fallback_limit条(取反后转正序)
        if cursor is not None:
            sliced_stmt = (
                select(SessionEventModel.event)
                .where(
                    SessionEventModel.session_id == session_id,
                    SessionEventModel.id > cursor,
                )
                .order_by(SessionEventModel.id.asc())
                .limit(limit)
            )
            found = True
            rows = (await self.db_session.execute(sliced_stmt)).scalars().all()
        else:
            sliced_stmt = (
                select(SessionEventModel.event)
                .where(SessionEventModel.session_id == session_id)
                .order_by(SessionEventModel.id.desc())
                .limit(fallback_limit if fallback_limit > 0 else 0)
            )
            found = False
            # desc取最近N条后反转,恢复事件时间正序(与jsonb切片语义一致)
            rows = list(reversed(
                (await self.db_session.execute(sliced_stmt)).scalars().all()
            ))

        # 4.反序列化为BaseEvent(单条损坏跳过,不阻断补发)
        events: List[BaseEvent] = []
        for ev_dict in rows:
            try:
                events.append(_EVENT_ADAPTER.validate_python(ev_dict))
            except Exception:
                logger.warning(f"Session [{session_id}] event deserialization failed, skipped: {ev_dict.get('id')}")
        return (events, found)

    async def _get_events_after_from_jsonb(
        self, session_id: str, last_event_id: str, limit: int, fallback_limit: int,
    ) -> Optional[Tuple[List[BaseEvent], bool]]:
        """jsonb路径读(原实现保留:开关关闭/迁移窗口期回退)"""
        # 1.仅查询events列(避免加载memories/files等大字段)
        stmt = select(SessionModel.events).where(SessionModel.id == session_id)
        result = await self.db_session.execute(stmt)
        events_data = result.scalar_one_or_none()
        if events_data is None:
            return None  # 会话不存在

        if not events_data:
            return ([], False)  # 会话存在但无事件

        # 2.在事件列表中定位last_event_id
        found_index = -1
        for i, ev in enumerate(events_data):
            if ev.get("id") == last_event_id:
                found_index = i
                break

        # 3.按定位结果切片
        if found_index >= 0:
            sliced = events_data[found_index + 1: found_index + 1 + limit]
            found = True
        else:
            # 未命中: 回退补发最近fallback_limit条
            sliced = events_data[-fallback_limit:] if fallback_limit > 0 else []
            found = False

        # 4.反序列化为BaseEvent(仅对需要的切片做转换)
        events: List[BaseEvent] = []
        for ev_dict in sliced:
            try:
                events.append(_EVENT_ADAPTER.validate_python(ev_dict))
            except Exception:
                # 单条事件损坏不阻断补发,跳过并记录
                logger.warning(f"Session [{session_id}] event deserialization failed, skipped: {ev_dict.get('id')}")
        return (events, found)

    async def add_event(self, session_id: str, event: BaseEvent) -> None:
        """追加一条会话事件

        Args:
            session_id: 会话 ID
            event: 事件对象
        """
        # 1.将event序列化为json并清洗PostgreSQL不支持的字符;
        #    工具事件function_result.data超限瘦身(BE, 与sanitize同为持久化边界治理)
        event_data = _slim_tool_result_payload(
            sanitize_for_postgres(event.model_dump(mode="json")),
        )

        # 2.双写行表(幂等:回填迁移与新写并发时同event_id只落一行;
        #    消息类事件同步计算FTS向量,L3跨会话召回索引)
        self.db_session.add(SessionEventModel(
            session_id=session_id,
            event_id=str(event_data.get("id") or ""),
            event=event_data,
            search_vector=_build_event_search_vector(event_data),
        ))

        # 3.构建原子更新语句并执行(权威jsonb列,行为与拆表前完全一致)
        # 轮次信号(账本展示的等待原因/失败摘要)并入同一条 UPDATE, 不增加数据库往返;
        # 开关关闭时不写这两列(保持 NULL), 响应与改动前逐项一致
        values: Dict[str, Any] = {
            "events": func.coalesce(SessionModel.events, cast([], JSONB)) + cast([event_data], JSONB),
        }
        if is_ledger_signals_enabled():
            signals = derive_turn_signals(event)
            if signals is not None:
                values["wait_reason"] = signals.wait_reason
                values["failure_summary"] = signals.failure_summary
        stmt = update(SessionModel).where(SessionModel.id == session_id).values(**values)
        result = await self.db_session.execute(stmt)

        # 4.检查是否新增成功
        if result.rowcount == 0:
            raise ValueError(f"会话[{session_id}]不存在，请核实后重试")

    async def fork_session(self, session: Session) -> None:
        """创建分叉会话

        Args:
            session: 会话领域对象
        """
        # 1.存在性校验
        exists = (
            await self.db_session.execute(
                select(SessionModel.id).where(SessionModel.id == session.id)
            )
        ).scalar_one_or_none()
        if exists:
            raise ValueError(f"会话[{session.id}]已存在,分叉须使用新会话id")

        # 2.插入会话行(events jsonb前缀随from_domain写入)
        self.db_session.add(SessionModel.from_domain(session))

        # 3.行表批量复制(时间线保留原值)
        for event in session.events:
            event_data = _slim_tool_result_payload(
                sanitize_for_postgres(event.model_dump(mode="json"))
            )
            created_at = event_data.get("created_at")
            self.db_session.add(SessionEventModel(
                session_id=session.id,
                event_id=str(event_data.get("id") or ""),
                event=event_data,
                search_vector=_build_event_search_vector(event_data),
                created_at=_parse_event_created_at(created_at),
            ))

    async def search_events(
            self,
            user_id: str,
            query_tsquery: str,
            top_k: int = 5,
            exclude_session_id: Optional[str] = None,
            exclude_session_ids: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """检索会话事件

        Args:
            user_id: 用户 ID
            query_tsquery: 参数
            top_k: 参数
            exclude_session_id: 需排除的单个会话 ID
            exclude_session_ids: 需批量排除的会话 ID 列表（分支家族隔离）
        """
        if not query_tsquery.strip():
            return []

        ts_query = func.to_tsquery("simple", query_tsquery)
        rank_expr = func.ts_rank(SessionEventModel.search_vector, ts_query)
        conditions = [
            SessionModel.user_id == user_id,
            SessionEventModel.search_vector.op("@@")(ts_query),
        ]
        excluded_ids = {sid for sid in (exclude_session_ids or []) if sid}
        if exclude_session_id:
            excluded_ids.add(exclude_session_id)
        if excluded_ids:
            conditions.append(SessionEventModel.session_id.notin_(sorted(excluded_ids)))
        stmt = (
            select(
                SessionEventModel.session_id,
                SessionModel.title,
                SessionEventModel.event,
                rank_expr.label("rank"),
                SessionEventModel.created_at,
            )
            .join(SessionModel, SessionModel.id == SessionEventModel.session_id)
            .where(and_(*conditions))
            .order_by(rank_expr.desc(), SessionEventModel.created_at.desc())
            .limit(top_k)
        )
        result = await self.db_session.execute(stmt)
        return [
            {
                "session_id": session_id,
                "title": title,
                "role": event.get("role"),
                "message": event.get("message"),
                "created_at": created_at,
                "rank": float(rank or 0.0),
            }
            for session_id, title, event, rank, created_at in result.all()
        ]

