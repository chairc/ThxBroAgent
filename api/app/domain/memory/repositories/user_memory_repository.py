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

"""用户长期记忆仓储协议(L2, 双形态升级方案轨道三M1)

约定(对齐 knowledge_repository):
- 检索词由服务层经CJK分词器以" | "拼装(token白名单保证无tsquery注入面),
  仓储仅参数化传入to_tsquery
- 一切查询以user_id属主过滤为红线; 删除仅支持软删(status→archived)
- 分域: memory_scope=None表示不限域(管理端总览/我的记忆页),
  shared=用户域, isolated=按bot_id分片的Bot角色域,
  project=按project_id分片的项目域
"""
from abc import ABC, abstractmethod
from typing import List, Optional

from app.domain.memory.models.user_memory import UserMemory


class UserMemoryRepository(ABC):
    """用户长期记忆仓储协议"""

    @abstractmethod
    async def save(self, memory: UserMemory) -> None:
        """保存用户记忆

        Args:
            memory: 参数
        """
        ...

    @abstractmethod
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
        ...

    @abstractmethod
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
        ...

    @abstractmethod
    async def list_all(
            self, limit: int = 500, offset: int = 0, active_only: bool = False,
    ) -> List[UserMemory]:
        """查询全部用户记忆

        Args:
            limit: 返回数量上限
            offset: 偏移量
            active_only: 是否仅返回启用记录
        """
        ...

    @abstractmethod
    async def count_all(self, active_only: bool = False) -> int:
        """统计全部用户记忆数量

        Args:
            active_only: 是否仅统计启用记录
        """
        ...

    @abstractmethod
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
        ...

    @abstractmethod
    async def archive(self, user_id: str, memory_id: str) -> bool:
        """归档记录

        Args:
            user_id: 用户 ID
            memory_id: 记忆 ID
        """
        ...

    @abstractmethod
    async def archive_any(self, memory_id: str) -> bool:
        """归档任意归属的记录

        Args:
            memory_id: 记忆 ID
        """
        ...
