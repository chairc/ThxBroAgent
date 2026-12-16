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

"""DeepSeek原生搜索/抓取适配器 - 官方 Search/Fetch API(2026-11 CB轮)

文档: https://api-docs.deepseek.com/zh-cn/guides/search
- Search: POST /v1/tools/search {query, count, need_content} → results[]
  (title/url/snippet/summary/content/date/authority/rerank_score)
- Fetch:  POST /v1/tools/fetch {url} → {title, content(Markdown)}
- 鉴权与LLM同源Bearer Key; 按成功请求计费(失败/空结果不计费)
- 重试策略(官方): HTTP 408/429/5xx 等待后重试, 其余4xx 严禁重试
- QPS限制: Search=100/账号, Fetch=25/账号(并发用信号量收敛)
引擎定位: DeepSeek为主, SearXNG为兜底(见service_dependencies装配)
"""
import asyncio
import logging
from datetime import date, timedelta
from typing import List, Optional

import httpx

from app.domain.ports.search.search import ContentFetcher, SearchEngine
from app.domain.agents.models.search import SearchResults, SearchResultItem
from app.domain.agents.models.tool_result import ToolResult

logger = logging.getLogger(__name__)

_DEFAULT_BASE_URL = "https://api.deepseek.com"
_DEFAULT_TIMEOUT = 15.0
_MAX_RETRIES = 2            # 408/429/5xx 重试次数(官方建议等待后重试)
_RETRY_BACKOFF_SECONDS = 1  # 重试退避基数(1s, 2s)
_MAX_RESULTS = 10           # 单次搜索返回条数(count上限50,取项目惯例值)
_MAX_SNIPPET_LENGTH = 600   # snippet采用官方summary(600-800字符为模型阅读优化)

# date_range → after: 语法映射(DeepSeek搜索无独立时间参数,官方以after:操作符承载)
_DATE_RANGE_DAYS = {
    "past_hour": 1,
    "past_day": 1,
    "past_week": 7,
    "past_month": 30,
    "past_year": 365,
}

# 重试白名单: 官方文档明确"等待后重试"的状态码
_RETRYABLE_STATUS = frozenset({408, 429, 500, 502, 503, 504})


class _DeepSeekClientBase:
    """Search/Fetch共享的请求底座: Bearer鉴权 + 状态码分级重试"""

    def __init__(self, api_key: str, base_url: str = _DEFAULT_BASE_URL,
                 timeout: float = _DEFAULT_TIMEOUT) -> None:
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout

    async def _post(self, path: str, payload: dict) -> Optional[dict]:
        """POST请求,成功返回JSON;重试耗尽或不可重试错误返回None

        4xx(除408/429)按官方建议不重试,由调用方走兜底引擎。
        """
        url = f"{self._base_url}{path}"
        for attempt in range(1, _MAX_RETRIES + 1):
            try:
                async with httpx.AsyncClient(timeout=self._timeout) as client:
                    response = await client.post(
                        url,
                        json=payload,
                        headers={
                            "Authorization": f"Bearer {self._api_key}",
                            "Content-Type": "application/json",
                        },
                    )
                if response.status_code == 200:
                    return response.json()
                if response.status_code not in _RETRYABLE_STATUS:
                    logger.warning(
                        f"DeepSeek API non-retryable error HTTP {response.status_code}: "
                        f"{response.text[:200]}"
                    )
                    return None
                logger.warning(
                    f"DeepSeek API HTTP {response.status_code} "
                    f"(attempt {attempt}/{_MAX_RETRIES}, retrying in {_RETRY_BACKOFF_SECONDS * attempt}s)"
                )
            except Exception as e:
                logger.warning(
                    f"DeepSeek API request exception (attempt {attempt}/{_MAX_RETRIES}): {e}"
                )
            await asyncio.sleep(_RETRY_BACKOFF_SECONDS * attempt)
        return None


class DeepSeekSearchEngine(_DeepSeekClientBase, SearchEngine):
    """DeepSeek官方搜索引擎 - 自研搜索服务,summary面向模型阅读优化"""

    async def invoke(self, query: str, date_range: Optional[str] = None) -> ToolResult[SearchResults]:
        # date_range经after:操作符承载(如 past_week → "query after:2026-10-30")
        """调用搜索引擎

        Args:
            query: 查询文本
            date_range: 日期范围
        """
        effective_query = query
        if date_range and date_range in _DATE_RANGE_DAYS and date_range != "all":
            after_date = date.today() - timedelta(days=_DATE_RANGE_DAYS[date_range])
            effective_query = f"{query} after:{after_date.isoformat()}"

        data = await self._post("/v1/tools/search", {
            "query": effective_query,
            "count": _MAX_RESULTS,
            "need_content": False,  # 正文按需经fetch_content单条抓取(避免整页token膨胀)
            "ori_question": query,  # 原始问题辅助意图理解
        })
        if data is None:
            return self._error_result(query, date_range, "DeepSeek搜索服务不可用")

        results = [
            SearchResultItem(
                url=item.get("url", ""),
                title=item.get("title", ""),
                # summary(600-800字符)面向模型阅读,优于snippet(100-200字符前端展示)
                snippet=self._clip(item.get("summary") or item.get("snippet") or ""),
            )
            for item in data.get("results", [])
            if item.get("url") and item.get("title")
        ]
        return ToolResult(
            success=True,
            data=SearchResults(
                query=query,
                date_range=date_range,
                total_results=len(results),
                results=results,
            ),
        )

    @staticmethod
    def _clip(text: str) -> str:
        return text if len(text) <= _MAX_SNIPPET_LENGTH else text[:_MAX_SNIPPET_LENGTH] + "..."

    @staticmethod
    def _error_result(query: str, date_range: Optional[str], message: str) -> ToolResult[SearchResults]:
        return ToolResult(
            success=False,
            message=message,
            data=SearchResults(query=query, date_range=date_range, total_results=0, results=[]),
        )


class DeepSeekContentFetcher(_DeepSeekClientBase, ContentFetcher):
    """DeepSeek官方Fetch抓取器 - 服务端渲染为Markdown正文(替代bs4去噪)"""

    def __init__(self, api_key: str, base_url: str = _DEFAULT_BASE_URL,
                 timeout: float = _DEFAULT_TIMEOUT, max_chars: int = 10000) -> None:
        super().__init__(api_key, base_url, timeout)
        self._max_chars = max_chars
        # Fetch账号级QPS=25,并发收敛到3留出重试余量
        self._semaphore = asyncio.Semaphore(3)

    async def fetch(self, url: str) -> ToolResult[str]:
        """获取搜索结果

        Args:
            url: URL 地址
        """
        async with self._semaphore:
            data = await self._post("/v1/tools/fetch", {"url": url})
        if data is None:
            return ToolResult(success=False, message=f"DeepSeek Fetch抓取失败: {url}", data=None)
        content = data.get("content") or ""
        if not content.strip():
            return ToolResult(success=False, message=f"DeepSeek Fetch无可提取正文: {url}", data=None)
        if len(content) > self._max_chars:
            content = content[:self._max_chars] + "..."
        return ToolResult(success=True, message="抓取成功", data=content)

    async def fetch_many(self, urls: List[str]) -> List[ToolResult[str]]:
        """批量获取

        Args:
            urls: URL 列表
        """
        if not urls:
            return []
        return list(await asyncio.gather(*(self.fetch(url) for url in urls)))


class FallbackContentFetcher(ContentFetcher):
    """正文抓取降级策略: 主抓取器失败(404/拦截/JS渲染页)时切换备用抓取器"""

    def __init__(self, primary: ContentFetcher, fallback: ContentFetcher) -> None:
        self._primary = primary
        self._fallback = fallback

    async def fetch(self, url: str) -> ToolResult[str]:
        """获取搜索结果

        Args:
            url: URL 地址
        """
        result = await self._primary.fetch(url)
        if result.success and result.data:
            return result
        logger.info(f"Content fetch fallback triggered: {url}, switching to backup fetcher")
        return await self._fallback.fetch(url)

    async def fetch_many(self, urls: List[str]) -> List[ToolResult[str]]:
        """批量获取

        Args:
            urls: URL 列表
        """
        if not urls:
            return []
        return list(await asyncio.gather(*(self.fetch(url) for url in urls)))