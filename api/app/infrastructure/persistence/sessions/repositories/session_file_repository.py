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
from typing import Any, Dict, List, Optional

from sqlalchemy import select, update, func, cast, and_
from sqlalchemy.dialects.postgresql import JSONB, JSONPATH

from app.domain.files.models.file import File
from app.infrastructure.db_sanitize import sanitize_for_postgres
from app.infrastructure.persistence.sessions.models.session import SessionModel

logger = logging.getLogger(__name__)

# 同路径文件历史版本保留上限(upsert_file): 防长会话反复改写同一文件
# 导致session.files JSONB无限膨胀;超出按追加顺序(时间序)淘汰最旧版本
from app.infrastructure.persistence.sessions.repositories.session_repository_support import (
    _merge_file_versions,
)

class SessionFileRepositoryMixin:
    """会话仓储的file职责。"""

    async def get_files_for_sessions(self, session_ids: List[str]) -> Dict[str, List[Dict[str, Any]]]:
        """批量读取会话文件记录

        Args:
            session_ids: 会话 ID 列表
        """
        if not session_ids:
            return {}
        stmt = select(SessionModel.id, SessionModel.files).where(
            SessionModel.id.in_(session_ids),
        )
        result = await self.db_session.execute(stmt)
        files_map: Dict[str, List[Dict[str, Any]]] = {}
        for record in result.all():
            files = record.files or []
            if files:
                files_map[record.id] = files
        return files_map

    async def add_file(self, session_id: str, file: File) -> None:
        """登记会话文件

        Args:
            session_id: 会话 ID
            file: 文件对象
        """
        # 1.将file序列化为json并清洗PostgreSQL不支持的字符
        file_data = sanitize_for_postgres(file.model_dump(mode="json"))

        # 2.构建原子更新语句并执行
        stmt = (
            update(SessionModel)
            .where(SessionModel.id == session_id)
            .values(
                files=func.coalesce(SessionModel.files, cast([], JSONB)) + cast([file_data], JSONB),
            )
        )
        result = await self.db_session.execute(stmt)

        # 3.检查是否新增成功
        if result.rowcount == 0:
            raise ValueError(f"会话[{session_id}]不存在，请核实后重试")

    async def remove_file(self, session_id: str, file_id: str) -> None:
        """移除会话文件

        Args:
            session_id: 会话 ID
            file_id: 文件 ID
        """
        # 1.查询会话记录并加锁
        stmt = select(SessionModel).where(SessionModel.id == session_id).with_for_update()
        result = await self.db_session.execute(stmt)
        record = result.scalar_one_or_none()

        # 2.检查会话记录是否存在
        if not record:
            raise ValueError(f"会话[{session_id}]不存在，请核实后重试")

        # 3.会话记录存在在，则在内存中过滤files
        if not record.files:
            return
        original_length = len(record.files)
        new_files = [file for file in record.files if file.get("id") != file_id]

        # 4.判断文件长度是否有变化
        if len(new_files) == original_length:
            return

        # 5.更新数据
        record.files = new_files

    async def remove_files_by_path(self, session_id: str, filepath: str) -> int:
        """按路径移除会话文件

        Args:
            session_id: 会话 ID
            filepath: 文件路径
        """
        # 1.查询会话文件列表并加锁
        stmt = select(SessionModel.files).where(SessionModel.id == session_id).with_for_update()
        result = await self.db_session.execute(stmt)
        files = result.scalar_one_or_none()

        # 2.判断是否有文件
        if not files:
            return 0

        # 3.过滤掉所有匹配filepath的文件
        original_length = len(files)
        new_files = [f for f in files if f.get("filepath", "") != filepath]
        removed_count = original_length - len(new_files)

        if removed_count == 0:
            return 0

        # 4.直接SQL更新(避免ORM JSONB变更追踪问题)
        update_stmt = (
            update(SessionModel)
            .where(SessionModel.id == session_id)
            .values(files=cast(new_files, JSONB))
        )
        await self.db_session.execute(update_stmt)

        return removed_count

    async def upsert_file(self, session_id: str, file: File) -> None:
        """新增或更新会话文件

        Args:
            session_id: 会话 ID
            file: 文件对象
        """
        # 1.行锁读取现有文件列表(行存在即锁定,含files为NULL的会话)
        stmt = select(SessionModel.files).where(SessionModel.id == session_id).with_for_update()
        result = await self.db_session.execute(stmt)
        files = result.scalar_one_or_none()
        if files is None:
            # 区分会话不存在与无文件: 无锁复查会话存在性
            exists_result = await self.db_session.execute(
                select(SessionModel.id).where(SessionModel.id == session_id)
            )
            if exists_result.scalar_one_or_none() is None:
                raise ValueError(f"会话[{session_id}]不存在，请核实后重试")
            files = []

        # 2.核心合并(纯函数): 移除非SYNCED旧记录,保留SYNCED历史版本(限量)
        file_data = sanitize_for_postgres(file.model_dump(mode="json"))
        new_files = _merge_file_versions(files, file_data)

        # 3.直接SQL更新(避免ORM JSONB变更追踪问题)
        update_stmt = (
            update(SessionModel)
            .where(SessionModel.id == session_id)
            .values(files=cast(new_files, JSONB))
        )
        await self.db_session.execute(update_stmt)

    async def get_file_by_path(self, session_id: str, filepath: str) -> Optional[File]:
        """按路径查询会话文件

        Args:
            session_id: 会话 ID
            filepath: 文件路径
        """
        # 1.构建语句查询文件列表
        stmt = select(SessionModel.files).where(SessionModel.id == session_id)
        result = await self.db_session.execute(stmt)
        files = result.scalar_one_or_none()

        # 2.判断是否为空，如果不存在则返回None
        if not files:
            return None

        # 3.倒序遍历,命中即返回(最新版本优先)
        for file in reversed(files):
            if file.get("filepath", "") == filepath:
                return File(**file)

        return None

    async def get_file_by_key(self, session_id: str, key: str) -> Optional[File]:
        """按键查询会话文件

        Args:
            session_id: 会话 ID
            key: 文件键
        """
        if not key:
            return None
        stmt = select(SessionModel.files).where(SessionModel.id == session_id)
        result = await self.db_session.execute(stmt)
        files = result.scalar_one_or_none()
        if not files:
            return None
        for file in reversed(files):
            if file.get("key", "") == key:
                return File(**file)
        return None

    async def list_sessions_with_unfinished_files(self) -> List[Dict[str, Any]]:
        """查询存在未完结同步文件(SYNCING/PENDING)的会话(文件同步对账专用)

        DB级JSONB路径过滤,仅命中行才加载files列,再Python侧筛出未完结文件,
        避免全量会话扫描。无沙箱的会话无法补传,直接跳过。
        """
        # 1.DB级过滤: files中存在SYNCING/PENDING元素且会话持有沙箱
        unfinished_path = cast(
            '$[*] ? (@.sync_status == "SYNCING" || @.sync_status == "PENDING")',
            JSONPATH,
        )
        stmt = (
            select(SessionModel.id, SessionModel.sandbox_id, SessionModel.files)
            .where(
                and_(
                    SessionModel.sandbox_id.isnot(None),
                    SessionModel.files.isnot(None),
                    func.jsonb_path_exists(SessionModel.files, unfinished_path),
                )
            )
        )
        result = await self.db_session.execute(stmt)

        # 2.组装轻量摘要(Python侧二次过滤,兼容旧数据缺sync_status字段)
        summaries: List[Dict[str, Any]] = []
        for session_id, sandbox_id, files in result.all():
            unfinished = [
                f for f in (files or [])
                if f.get("sync_status") in ("SYNCING", "PENDING")
            ]
            if unfinished:
                summaries.append({
                    "session_id": session_id,
                    "sandbox_id": sandbox_id or "",
                    "files": unfinished,
                })
        return summaries

