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

"""工业级DOM浏览器实现 - 纯DOM结构驱动、CDP原生连接、SPA适配、上下文压缩、五级容错、并发安全、操作指标"""
import logging
import time
from typing import Optional


from app.domain.agents.models.tool_result import ToolResult

logger = logging.getLogger(__name__)


class PlaywrightBrowserNetworkMixin:
    """Playwright 浏览器适配器的network职责。"""

    def _attach_network_listeners(self) -> None:
        """挂载XHR/fetch请求监听,供browser_network_requests工具查询
        失败仅记debug日志,不影响浏览器主流程。"""
        try:
            self.page.on("request", self._on_network_request)
            self.page.on("response", self._on_network_response)
        except Exception as e:
            logger.debug(f"Failed to attach network request listener (non-blocking): {str(e)}")

    def _on_network_request(self, request) -> None:
        """请求回调: 仅记录xhr/fetch类型,排除图片/脚本/样式等静态资源。回调内全try/except绝不影响页面"""
        try:
            if request.resource_type not in ("xhr", "fetch"):
                return
            self._network_log.append({
                "url": request.url,
                "method": request.method,
                "resource_type": request.resource_type,
                "start_time": time.time(),
                "status": None,
                "duration_ms": None,
            })
        except Exception:
            pass

    def _on_network_response(self, response) -> None:
        """响应回调: 回填同URL最近一条未完成请求的状态与耗时"""
        try:
            if response.request.resource_type not in ("xhr", "fetch"):
                return
            for entry in reversed(self._network_log):
                if entry.get("url") == response.url and entry.get("status") is None:
                    entry["status"] = response.status
                    start = entry.get("start_time")
                    if start:
                        entry["duration_ms"] = int((time.time() - start) * 1000)
                    break
        except Exception:
            pass

    async def network_requests(
            self,
            max_entries: int = 20,
            url_filter: Optional[str] = None,
            clear: bool = False,
    ) -> ToolResult:
        """获取已捕获的XHR/fetch请求列表(SPA异步通信信号)

        用于判断异步加载是否完成、排查接口报错。可选按URL子串过滤、获取后清空日志。
        仅记录xhr/fetch类型(排除图片/脚本等静态资源)。

        Args:
            max_entries: 最大条目数
            url_filter: URL 过滤
            clear: 是否清理
        """
        start = time.monotonic()
        async with self._operation_lock:
            try:
                entries = list(self._network_log)
                # URL子串过滤,排查特定接口
                if url_filter:
                    entries = [e for e in entries if url_filter in e.get("url", "")]
                entries = entries[-max_entries:] if max_entries > 0 else entries
                result = ToolResult(success=True, data={
                    "requests": entries,
                    "total_captured": len(self._network_log),
                })
                # 获取后清空,避免历史日志累积干扰下次排查
                if clear:
                    self._network_log.clear()
            except Exception as e:
                result = ToolResult(success=False, message=f"获取网络请求列表失败: {str(e)}")
        self._log_action(
            "network_requests", result.success, time.monotonic() - start,
            max_entries=max_entries, url_filter=url_filter, clear=clear,
        )
        return result

