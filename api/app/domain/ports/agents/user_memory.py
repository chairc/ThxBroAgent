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

"""用户长期记忆端口

记忆工具（`UserMemoryTool`）只依赖本协议；记忆项以结构化视图暴露，
避免引用应用层定义的返回值类型。
"""
from typing import Optional, Protocol, Sequence, Tuple


class UserMemoryView(Protocol):
    """用户记忆项的结构化视图"""

    content: str
    category: str


class UserMemoryStore(Protocol):
    """用户长期记忆读写能力"""

    async def get_snapshot(
            self,
            user_id: str,
            memory_scope: str = "shared",
            bot_id: str = "",
            project_id: str = "",
    ) -> Optional[str]:
        """构建会话启动时的记忆快照

        Args:
            user_id: 用户 ID
            memory_scope: 记忆分域
            bot_id: Bot 分域键
            project_id: 项目分域键

        Returns:
            快照文本；无记忆时返回 None
        """
        ...

    async def save(
            self,
            user_id: str,
            content: str,
            category: str = "fact",
            source_session_id: str = "",
            memory_scope: str = "shared",
            bot_id: str = "",
            project_id: str = "",
    ) -> Tuple[bool, str]:
        """沉淀一条用户记忆

        Args:
            user_id: 用户 ID
            content: 记忆内容
            category: 记忆分类
            source_session_id: 来源会话 ID
            memory_scope: 记忆分域
            bot_id: Bot 分域键
            project_id: 项目分域键

        Returns:
            (是否新增, 提示信息)
        """
        ...

    async def search(
            self,
            user_id: str,
            query: str,
            top_k: int = 5,
            extra_tokens: Optional[list[str]] = None,
            fetch_k: Optional[int] = None,
            memory_scope: str = "shared",
            bot_id: str = "",
            project_id: str = "",
    ) -> Sequence[UserMemoryView]:
        """按关键词检索用户记忆

        Args:
            user_id: 用户 ID
            query: 检索词
            top_k: 返回条数
            extra_tokens: 查询扩展 token
            fetch_k: 宽召回内部检索条数
            memory_scope: 记忆分域
            bot_id: Bot 分域键
            project_id: 项目分域键

        Returns:
            命中记忆列表
        """
        ...
