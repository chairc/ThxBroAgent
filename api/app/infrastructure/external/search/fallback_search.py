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

"""搜索引擎降级策略 - 主引擎失败时自动切换备用引擎(通用装饰器,与具体引擎解耦)"""
import logging
from typing import Optional

from app.domain.ports.search.search import SearchEngine
from app.domain.agents.models.search import SearchResults
from app.domain.agents.models.tool_result import ToolResult

logger = logging.getLogger(__name__)


class FallbackSearchEngine(SearchEngine):
    """搜索引擎降级策略：主引擎失败时自动切换到备用引擎"""

    def __init__(self, primary: SearchEngine, fallback: SearchEngine, min_results: int = 1):
        self._primary = primary
        self._fallback = fallback
        self._min_results = min_results

    async def invoke(self, query: str, date_range: Optional[str] = None) -> ToolResult[SearchResults]:
        """调用搜索引擎

        Args:
            query: 查询文本
            date_range: 日期范围
        """
        result = await self._primary.invoke(query, date_range)

        if result.success and result.data and len(result.data.results) >= self._min_results:
            return result

        primary_info = f"Primary engine returned {len(result.data.results) if result.data else 0} results" if result.success else f"Primary engine failed: {result.message}"
        logger.info(f"Search fallback triggered - {primary_info}, switching to backup engine")

        fallback_result = await self._fallback.invoke(query, date_range)

        if fallback_result.success and fallback_result.data and len(fallback_result.data.results) >= self._min_results:
            return fallback_result

        if result.success and result.data and result.data.results:
            return result

        return fallback_result