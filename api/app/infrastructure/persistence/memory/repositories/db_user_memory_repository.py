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

"""用户长期记忆PG仓储实现(L2, 双形态升级方案轨道三M1)

FTS链路与knowledge_chunks/session_events同款: 写入端应用层CJK bigram预分词
→ to_tsvector('simple', tokens); 查询端服务层分词" | "拼装 → to_tsquery。
"""
from datetime import datetime
from typing import List, Optional

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.memory.models.user_memory import UserMemory
from app.domain.memory.repositories.user_memory_repository import UserMemoryRepository
from app.domain.knowledge.text.cjk_tokenizer import join_tokens, tokenize
from app.infrastructure.persistence.memory.models.user_memory import UserMemoryModel


def _to_model_values(memory: UserMemory) -> dict:
    """领域模型 → 行值(search_vector由content预分词生成)"""
    tokens_text = join_tokens(tokenize(memory.content))
    return {
        "id": memory.id,
        "user_id": memory.user_id,
        "content": memory.content,
        "category": memory.category,
        "source_session_id": memory.source_session_id,
        "status": memory.status,
        "memory_scope": memory.memory_scope,
        "bot_id": memory.bot_id,
        "project_id": memory.project_id,
        "search_vector": func.to_tsvector("simple", tokens_text),
    }


def _row_to_memory(row: UserMemoryModel) -> UserMemory:
    """ORM行 → 领域模型"""
    return UserMemory(
        id=row.id,
        user_id=row.user_id,
        content=row.content,
        category=row.category,
        source_session_id=row.source_session_id,
        status=row.status,
        memory_scope=row.memory_scope,
        bot_id=row.bot_id,
        project_id=row.project_id,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _scope_clause(query, memory_scope: Optional[str], bot_id: str, project_id: str = ""):
    """分域过滤条件(三处查询共用; None=不限域)"""
    if memory_scope is None:
        return query
    query = query.where(UserMemoryModel.memory_scope == memory_scope)
    if memory_scope == "isolated":
        query = query.where(UserMemoryModel.bot_id == (bot_id or ""))
    elif memory_scope == "project":
        query = query.where(UserMemoryModel.project_id == (project_id or ""))
    return query


class DBUserMemoryRepository(UserMemoryRepository):
    """基于Postgres的用户长期记忆仓储"""

    def __init__(self, db_session: AsyncSession):
        self.db_session = db_session

    async def save(self, memory: UserMemory) -> None:
        """保存用户记忆

        Args:
            memory: 参数
        """
        stmt = (
            pg_insert(UserMemoryModel)
            .values(_to_model_values(memory))
            .on_conflict_do_update(
                index_elements=[UserMemoryModel.id],
                set_={
                    "content": memory.content,
                    "category": memory.category,
                    "status": memory.status,
                    "memory_scope": memory.memory_scope,
                    "bot_id": memory.bot_id,
                    "project_id": memory.project_id,
                    "updated_at": datetime.now(),
                    "search_vector": func.to_tsvector(
                        "simple", join_tokens(tokenize(memory.content)),
                    ),
                },
            )
        )
        await self.db_session.execute(stmt)

    async def find_by_content(
            self, user_id: str, content: str,
            memory_scope: str = "shared", bot_id: str = "", project_id: str = "",
    ) -> Optional[UserMemory]:
        """按内容查找记录

        Args:
            user_id: 用户 ID
            content: 内容
            memory_scope: 参数
            bot_id: Bot ID
            project_id: 项目 ID
        """
        stmt = (
            select(UserMemoryModel)
            .where(
                UserMemoryModel.user_id == user_id,
                UserMemoryModel.content == content,
            )
        )
        stmt = _scope_clause(stmt, memory_scope, bot_id, project_id).limit(1)
        result = await self.db_session.execute(stmt)
        row = result.scalar_one_or_none()
        return _row_to_memory(row) if row is not None else None

    async def list_by_user(
            self, user_id: str, active_only: bool = True, limit: int = 200,
            memory_scope: Optional[str] = None, bot_id: str = "", project_id: str = "",
    ) -> List[UserMemory]:
        """按用户列出用户记忆

        Args:
            user_id: 用户 ID
            active_only: 参数
            limit: 返回数量上限
            memory_scope: 参数
            bot_id: Bot ID
            project_id: 项目 ID
        """
        stmt = select(UserMemoryModel).where(UserMemoryModel.user_id == user_id)
        if active_only:
            stmt = stmt.where(UserMemoryModel.status == "active")
        stmt = _scope_clause(stmt, memory_scope, bot_id, project_id)
        stmt = stmt.order_by(UserMemoryModel.updated_at.desc()).limit(limit)
        result = await self.db_session.execute(stmt)
        return [_row_to_memory(row) for row in result.scalars().all()]

    async def list_all(
            self, limit: int = 500, offset: int = 0, active_only: bool = False,
    ) -> List[UserMemory]:
        """查询全部用户记忆

        Args:
            limit: 返回数量上限
            offset: 偏移量
            active_only: 是否仅返回启用记录
        """
        stmt = select(UserMemoryModel)
        if active_only:
            stmt = stmt.where(UserMemoryModel.status == "active")
        stmt = (
            stmt.order_by(UserMemoryModel.updated_at.desc())
            .offset(max(0, offset))
            .limit(limit)
        )
        result = await self.db_session.execute(stmt)
        return [_row_to_memory(row) for row in result.scalars().all()]

    async def count_all(self, active_only: bool = False) -> int:
        """统计全部用户记忆数量

        Args:
            active_only: 是否仅统计启用记录
        """
        stmt = select(func.count()).select_from(UserMemoryModel)
        if active_only:
            stmt = stmt.where(UserMemoryModel.status == "active")
        result = await self.db_session.execute(stmt)
        return int(result.scalar() or 0)

    async def search(
            self, user_id: str, query_tsquery: str, top_k: int,
            memory_scope: Optional[str] = None, bot_id: str = "", project_id: str = "",
    ) -> List[UserMemory]:
        """执行检索

        Args:
            user_id: 用户 ID
            query_tsquery: 参数
            top_k: 参数
            memory_scope: 参数
            bot_id: Bot ID
            project_id: 项目 ID
        """
        if not query_tsquery.strip():
            return []
        ts_query = func.to_tsquery("simple", query_tsquery)
        rank_expr = func.ts_rank(UserMemoryModel.search_vector, ts_query)
        stmt = (
            select(UserMemoryModel, rank_expr.label("rank"))
            .where(
                UserMemoryModel.user_id == user_id,
                UserMemoryModel.status == "active",
                UserMemoryModel.search_vector.op("@@")(ts_query),
            )
        )
        stmt = _scope_clause(stmt, memory_scope, bot_id, project_id)
        stmt = stmt.order_by(rank_expr.desc(), UserMemoryModel.updated_at.desc()).limit(top_k)
        result = await self.db_session.execute(stmt)
        return [_row_to_memory(row) for row, _rank in result.all()]

    async def archive(self, user_id: str, memory_id: str) -> bool:
        """归档记录

        Args:
            user_id: 用户 ID
            memory_id: 记忆 ID
        """
        stmt = (
            update(UserMemoryModel)
            .where(
                UserMemoryModel.id == memory_id,
                UserMemoryModel.user_id == user_id,
            )
            .values(status="archived", updated_at=datetime.now())
        )
        result = await self.db_session.execute(stmt)
        return bool(result.rowcount)

    async def archive_any(self, memory_id: str) -> bool:
        """归档任意归属的记录

        Args:
            memory_id: 记忆 ID
        """
        stmt = (
            update(UserMemoryModel)
            .where(UserMemoryModel.id == memory_id)
            .values(status="archived", updated_at=datetime.now())
        )
        result = await self.db_session.execute(stmt)
        return bool(result.rowcount)
