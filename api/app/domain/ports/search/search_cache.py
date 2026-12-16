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

"""搜索结果缓存端口。"""
from __future__ import annotations
from typing import Optional, Protocol, runtime_checkable


@runtime_checkable
class ISearchCache(Protocol):
    """搜索结果缓存抽象；实现见 infrastructure.storage.search_cache"""

    async def get(self, query: str, session_id: str, date_range: str | None = None) -> Optional[list]:
        """读取搜索结果缓存

        Args:
            query: 检索词
            session_id: 会话 ID
            date_range: 日期范围过滤

        Returns:
            list | None: 命中返回结果列表，否则 None
        """
        ...

    async def set(self, results: list, session_id: str) -> None:
        """写入搜索结果缓存

        Args:
            results: 搜索结果列表
            session_id: 会话 ID
        """
        ...
