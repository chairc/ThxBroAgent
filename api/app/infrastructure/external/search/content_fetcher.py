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

"""网页正文抓取器 - httpx异步抓取 + BeautifulSoup去脚本样式 + 截断 + 重试 + 并发限流
用于深度研究场景，将搜索结果URL的全文内容提取为纯文本供LLM分析。
"""
import asyncio
import logging
import time
from typing import Dict, List, Optional
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup

from app.domain.ports.search.search import ContentFetcher
from app.domain.agents.models.tool_result import ToolResult

logger = logging.getLogger(__name__)

_DEFAULT_TIMEOUT = 8  # 单页抓取超时(秒)
_DEFAULT_CONNECT_TIMEOUT = 5  # 建连/TLS 握手超时(秒),黑洞域名秒级失败
_DEFAULT_MAX_RETRIES = 1  # 抓取失败重试次数(共 2 次尝试)
_DEFAULT_MAX_CHARS = 10000  # 正文截断阈值(字符)
_DEFAULT_MAX_CONCURRENCY = 5  # 最大并发抓取数(防雪崩)
_DEFAULT_HOST_FAILURE_THRESHOLD = 2  # 同域名连续失败多少次后熔断
_DEFAULT_HOST_COOLDOWN_SECONDS = 120  # 熔断冷却时长(秒),期间该域名直接快速失败

# 需要剥离的非正文标签：脚本/样式/导航/页眉页脚/表单/装饰元素
_STRIP_TAGS = ("script", "style", "header", "footer", "nav", "aside", "form", "svg", "noscript")

# 模拟主流浏览器UA，避免被部分站点拦截
_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
)


class WebContentFetcher(ContentFetcher):
    """网页正文抓取器 - 异步httpx + bs4去噪 + 重试 + 并发限流 + 域级快速失败"""

    def __init__(
            self,
            timeout: float = _DEFAULT_TIMEOUT,
            max_retries: int = _DEFAULT_MAX_RETRIES,
            max_chars: int = _DEFAULT_MAX_CHARS,
            max_concurrency: int = _DEFAULT_MAX_CONCURRENCY,
            connect_timeout: float = _DEFAULT_CONNECT_TIMEOUT,
            host_failure_threshold: int = _DEFAULT_HOST_FAILURE_THRESHOLD,
            host_cooldown_seconds: int = _DEFAULT_HOST_COOLDOWN_SECONDS,
            host_denylist: Optional[List[str]] = None,
    ) -> None:
        """构造函数，完成抓取器参数初始化

        Args:
            connect_timeout: 建连/TLS 握手阶段超时,不传则用整体超时
            host_failure_threshold: 同域名连续失败次数阈值,达到后进入冷却
            host_cooldown_seconds: 冷却时长,期间该域名直接快速失败
            host_denylist: 域级黑名单(后缀匹配),默认空;不硬编码具体域名
        """
        self._timeout = timeout
        self._connect_timeout = min(connect_timeout, timeout)
        self._max_retries = max_retries
        self._max_chars = max_chars
        self._semaphore = asyncio.Semaphore(max_concurrency)
        self._host_failure_threshold = max(1, host_failure_threshold)
        self._host_cooldown_seconds = host_cooldown_seconds
        self._host_denylist = tuple(
            host.strip().lower() for host in (host_denylist or []) if host.strip()
        )
        self._host_failures: Dict[str, int] = {}
        self._host_blocked_until: Dict[str, float] = {}

    async def fetch(self, url: str) -> ToolResult[str]:
        """抓取单个URL的网页正文，返回去噪后的纯文本

        Args:
            url: URL 地址
        失败时返回ToolResult(success=False)，不影响调用方主流程。"""
        host = self._extract_host(url)
        fast_fail = self._fast_fail_reason(host)
        if fast_fail:
            logger.info(f"Fetch fast-failed [{url}]: {fast_fail}")
            return ToolResult(success=False, message=f"跳过抓取: {fast_fail}")
        async with self._semaphore:
            return await self._fetch_with_retry(url, host)

    async def fetch_many(self, urls: List[str]) -> List[ToolResult[str]]:
        """批量并发抓取多个URL，单失败不影响其他，返回与urls等长的结果列表

        Args:
            urls: URL 列表
        """
        if not urls:
            return []
        return await asyncio.gather(*[self.fetch(u) for u in urls])

    async def _fetch_with_retry(self, url: str, host: Optional[str]) -> ToolResult[str]:
        """带重试的抓取逻辑：超时或HTTP错误时重试，最多max_retries次"""
        last_error = ""
        unreachable = False
        for attempt in range(1, self._max_retries + 2):
            try:
                async with httpx.AsyncClient(
                        timeout=httpx.Timeout(self._timeout, connect=self._connect_timeout),
                        headers={"User-Agent": _USER_AGENT},
                        follow_redirects=True,
                ) as client:
                    response = await client.get(url)
                    response.raise_for_status()
                    text = self._extract_text(response.text)
                    self._record_host_success(host)
                    return ToolResult(success=True, data=text)
            except httpx.TimeoutException as e:
                last_error = f"请求超时: {str(e)}"
                unreachable = True
                logger.debug(f"Fetch [{url}] timed out (attempt {attempt})")
            except httpx.HTTPStatusError as e:
                last_error = f"HTTP {e.response.status_code}"
                # 4xx客户端错误不重试(除429外)
                if 400 <= e.response.status_code < 500 and e.response.status_code != 429:
                    self._record_host_success(host)
                    return ToolResult(success=False, message=f"抓取失败: {last_error}")
                logger.debug(f"Fetch [{url}] HTTP error (attempt {attempt}): {last_error}")
            except Exception as e:
                last_error = str(e)
                # 传输层错误(TCP/TLS 不可达)计入域名不可达,HTTP 错误不计
                unreachable = unreachable or isinstance(e, httpx.TransportError)
                logger.debug(f"Fetch [{url}] exception (attempt {attempt}): {last_error}")
        if unreachable:
            self._record_host_failure(host)
        return ToolResult(success=False, message=f"抓取失败(重试{self._max_retries}次): {last_error}")

    @staticmethod
    def _extract_host(url: str) -> Optional[str]:
        """提取URL主机名(小写),无法解析时返回None"""
        try:
            host = urlparse(url).hostname
        except ValueError:
            return None
        return host.lower() if host else None

    def _is_denied(self, host: str) -> bool:
        """域级黑名单匹配: 精确或后缀匹配(denylist 含 example.com 时命中 a.example.com)"""
        return any(host == denied or host.endswith(f".{denied}") for denied in self._host_denylist)

    def _fast_fail_reason(self, host: Optional[str]) -> Optional[str]:
        """判断域名是否应快速失败: 命中黑名单或处于熔断冷却期"""
        if not host:
            return None
        if self._is_denied(host):
            return f"域名 {host} 在抓取黑名单内(fetch_host_denylist)"
        blocked_until = self._host_blocked_until.get(host)
        if blocked_until and time.monotonic() < blocked_until:
            remaining = int(blocked_until - time.monotonic()) + 1
            return f"域名 {host} 连续不可达,熔断中(约{remaining}秒后重试)"
        return None

    def _record_host_success(self, host: Optional[str]) -> None:
        """成功即清零该域名的失败计数与熔断状态"""
        if not host:
            return
        self._host_failures.pop(host, None)
        self._host_blocked_until.pop(host, None)

    def _record_host_failure(self, host: Optional[str]) -> None:
        """记录域名不可达;达到阈值后进入冷却,冷却期内同域名请求直接快速失败"""
        if not host:
            return
        failures = self._host_failures.get(host, 0) + 1
        if failures < self._host_failure_threshold:
            self._host_failures[host] = failures
            return
        self._host_failures.pop(host, None)
        self._host_blocked_until[host] = time.monotonic() + self._host_cooldown_seconds
        logger.warning(
            f"Host [{host}] unreachable {failures} times consecutively, circuit opened for {self._host_cooldown_seconds}s"
        )

    def _extract_text(self, html: str) -> str:
        """从HTML提取纯文本：BeautifulSoup解析后剥离非正文标签，压缩空白并截断"""
        soup = BeautifulSoup(html, "html.parser")
        for tag in soup(_STRIP_TAGS):
            tag.decompose()
        text = soup.get_text(separator="\n", strip=True)
        # 压缩连续空行
        lines = [line.strip() for line in text.split("\n") if line.strip()]
        text = "\n".join(lines)
        return text[:self._max_chars]