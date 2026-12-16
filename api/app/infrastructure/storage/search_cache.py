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

"""搜索结果Redis缓存 - 基于RedisClient实现查询结果缓存，避免相同query重复调用搜索引擎。
缓存失败一律静默（warning），保证不阻塞搜索主流程。

多用户隔离(): 缓存Key包含session_id,实现会话级隔离,防止跨用户隐私泄露。
原Key=search:{sha256(query|date_range)}跨会话共享,用户A的搜索结果可被用户B命中。
现Key=search:{sha256(session_id|query|date_range)}会话级隔离,仅同一会话内复用缓存。
"""
import hashlib
import logging
from typing import Optional

from app.domain.agents.models.search import SearchResults
from app.infrastructure.storage.redis import RedisClient

logger = logging.getLogger(__name__)

_DEFAULT_TTL = 3600  # 默认缓存TTL(秒)，1小时
_DEFAULT_KEY_PREFIX = "search"  # 默认缓存key前缀


class SearchCache:
    """搜索结果缓存，封装RedisClient实现查询结果按session_id+query+date_range缓存

    多用户隔离: session_id作为Key组成部分,确保不同会话/用户的搜索缓存互不可见。
    """

    def __init__(
            self,
            redis_client: RedisClient,
            ttl: int = _DEFAULT_TTL,
            key_prefix: str = _DEFAULT_KEY_PREFIX,
    ) -> None:
        """构造函数，完成缓存参数初始化

        Args:
            redis_client: RedisClient实例（复用其连接池，便于测试mock）
            ttl: 缓存存活时间(秒)
            key_prefix: 缓存key前缀，用于命名空间隔离
        """
        self._redis_client = redis_client
        self._ttl = ttl
        self._key_prefix = key_prefix

    def _make_key(
            self, query: str, date_range: Optional[str], session_id: str,
    ) -> str:
        """根据session_id+query+date_range生成确定性缓存key

        多用户隔离: session_id作为Key首组成部分,确保不同会话缓存互不可见。
        Key格式: {prefix}:{sha256(session_id|query|date_range|all)}
        """
        normalized_date_range = date_range or "all"
        normalized_session_id = session_id or "global"
        raw = f"{normalized_session_id}|{query}|{normalized_date_range}"
        key_hash = hashlib.sha256(raw.encode("utf-8")).hexdigest()
        return f"{self._key_prefix}:{key_hash}"

    async def get(
            self, query: str, session_id: str, date_range: Optional[str] = None,
    ) -> Optional[SearchResults]:
        """查询缓存：命中返回SearchResults，未命中或异常返回None（不阻塞主流程）

        Args:
            query: 搜索查询字符串
            session_id: 会话ID(多用户隔离键)
            date_range: 时间范围过滤(可选)
        """
        try:
            key = self._make_key(query, date_range, session_id)
            data = await self._redis_client.client.get(key)
            if not data:
                return None
            return SearchResults.model_validate_json(data)
        except Exception as e:
            logger.warning(f"Search cache read failed, skipping cache: query={query}, error={str(e)}")
            return None

    async def set(self, results: SearchResults, session_id: str) -> None:
        """写入缓存：异常仅warning，不影响搜索结果返回

        Args:
            results: 搜索结果(含query/date_range字段)
            session_id: 会话ID(多用户隔离键)
        """
        try:
            key = self._make_key(results.query, results.date_range, session_id)
            await self._redis_client.client.set(key, results.model_dump_json(), ex=self._ttl)
        except Exception as e:
            logger.warning(f"Search cache write failed, skipping cache: query={results.query}, error={str(e)}")
