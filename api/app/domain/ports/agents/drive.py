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

"""文件库 Agent 能力端口。

供 Agent 工具使用，由应用层 DriveService 实现；领域工具不直接引用应用层实现。
"""
from typing import List, Optional, Protocol, Tuple

from app.domain.drive.models.drive import DriveContent, DriveEntry


class DriveAgentPort(Protocol):
    """文件库 Agent 能力协议"""

    async def list_entries(
            self,
            user_id: str,
            parent_id: Optional[str] = None,
            entry_filter: str = "all",
    ) -> List[DriveEntry]:
        """列出当前用户可见的节点

        Args:
            user_id: 用户 ID
            parent_id: 父目录 ID
            entry_filter: all / favorite / shared
        """
        ...

    async def search_entries(
            self, user_id: str, query: str, limit: int = 50,
    ) -> List[DriveEntry]:
        """检索当前用户可见的节点

        Args:
            user_id: 用户 ID
            query: 检索词
            limit: 返回上限
        """
        ...

    async def get_text_content(
            self, user_id: str, entry_id: str,
    ) -> Tuple[DriveEntry, DriveContent]:
        """读取文本节点正文

        Args:
            user_id: 用户 ID
            entry_id: 节点 ID
        """
        ...

    async def create_text_file(
            self,
            user_id: str,
            name: str,
            file_format: str,
            parent_id: Optional[str] = None,
            content: str = "",
    ) -> DriveEntry:
        """新建文本文件

        Args:
            user_id: 用户 ID
            name: 文件名
            file_format: markdown / html / text
            parent_id: 父目录 ID
            content: 初始正文
        """
        ...

    async def save_text_content(
            self,
            user_id: str,
            entry_id: str,
            content: str,
            base_updated_at,
    ) -> DriveEntry:
        """保存文本正文

        Args:
            user_id: 用户 ID
            entry_id: 节点 ID
            content: 新正文
            base_updated_at: 版本时间
        """
        ...
