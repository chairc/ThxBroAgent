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

from sqlalchemy import select, update, func, cast
from sqlalchemy.dialects.postgresql import JSONB

from app.domain.memory.models.memory import Memory
from app.infrastructure.db_sanitize import sanitize_for_postgres
from app.infrastructure.persistence.sessions.models.session import SessionModel

logger = logging.getLogger(__name__)

# 同路径文件历史版本保留上限(upsert_file): 防长会话反复改写同一文件
# 导致session.files JSONB无限膨胀;超出按追加顺序(时间序)淘汰最旧版本

class SessionMemoryRepositoryMixin:
    """会话仓储的memory职责。"""

    async def save_memory(self, session_id: str, agent_name: str, memory: Memory) -> None:
        """保存会话记忆

        Args:
            session_id: 会话 ID
            agent_name: Agent 名称
            memory: 记忆内容
        """
        # 1.将memory转换成为json结构
        memory_data = memory.model_dump(mode="json")
        # 清理image_url块的base64数据(替换为文本标记),仅作用于持久化副本
        messages = memory_data.get("messages")
        if isinstance(messages, list):
            memory_data["messages"] = Memory.strip_image_data(messages)
        # 清洗PostgreSQL不支持的字符
        memory_data = sanitize_for_postgres(memory_data)

        # 2.构建要打补丁的字典
        patch_data = {agent_name: memory_data}

        # 3.执行合并更新
        stmt = (
            update(SessionModel)
            .where(SessionModel.id == session_id)
            .values(
                memories=func.coalesce(SessionModel.memories, cast({}, JSONB)) + cast(patch_data, JSONB),
            )
        )
        result = await self.db_session.execute(stmt)

        # 4.检查是否更新成功
        if result.rowcount == 0:
            raise ValueError(f"会话[{session_id}]不存在，请核实后重试")

    async def get_memory(self, session_id: str, agent_name: str) -> Memory:
        """读取会话记忆

        Args:
            session_id: 会话 ID
            agent_name: Agent 名称
        """
        # 1.查询会话记忆信息
        stmt = (
            select(SessionModel.memories[agent_name])
            .where(SessionModel.id == session_id)
        )
        result = await self.db_session.execute(stmt)
        memory_data = result.scalar_one_or_none()

        # 2.如果存在记忆则直接返回
        if memory_data:
            return Memory(**memory_data)

        # 3.如果记忆不存在，则构建一个空记忆后返回
        return Memory(messages=[])

