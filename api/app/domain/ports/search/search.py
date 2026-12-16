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

"""搜索与正文抓取端口。

抽象搜索引擎与网页正文抓取能力。
"""
from typing import Protocol, Optional, List

from app.domain.agents.models.search import SearchResults
from app.domain.agents.models.tool_result import ToolResult


class SearchEngine(Protocol):
    """搜索引擎API接口协议"""

    async def invoke(self, query: str, date_range: Optional[str] = None) -> ToolResult[SearchResults]:
        """调用搜索引擎检索

        Args:
            query: 检索词
            date_range: 日期范围过滤；None 表示不限

        Returns:
            ToolResult[SearchResults]: 检索结果
        """
        ...


class ContentFetcher(Protocol):
    """网页正文抓取器接口协议，用于深度研究场景抓取搜索结果URL的全文内容"""

    async def fetch(self, url: str) -> ToolResult[str]:
        """抓取单个 URL 的网页正文

        Args:
            url: 目标 URL

        Returns:
            ToolResult[str]: 网页正文纯文本
        """
        ...

    async def fetch_many(self, urls: List[str]) -> List[ToolResult[str]]:
        """批量抓取多个 URL 的网页正文

        Args:
            urls: 目标 URL 列表

        Returns:
            list[ToolResult[str]]: 与 urls 等长的抓取结果
        """
        ...
