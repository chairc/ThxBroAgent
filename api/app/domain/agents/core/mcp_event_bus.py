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

"""MCP服务端推送事件总线(Q4 mcp_event触发入口)

MCP连接(会话内或常驻订阅器)收到服务端通知后,经本总线分发给订阅者。
分发采用后台任务,避免阻塞MCP会话的接收循环;单个订阅者异常被隔离,
不影响其他订阅者与MCP连接本身。
"""
import asyncio
import logging
from typing import Any, Awaitable, Callable, Dict, List, Optional

logger = logging.getLogger(__name__)

# 订阅者签名: (server_name, notification_method, payload) -> Awaitable
EventSubscriber = Callable[[str, str, Dict[str, Any]], Awaitable[None]]


def extract_notification(message: Any) -> Optional[tuple[str, Dict[str, Any]]]:
    """从MCP消息中提取服务端通知的方法与载荷

    Returns:
        (method, payload);非通知类消息(请求/异常)返回None
    """
    root = getattr(message, "root", None)
    if root is None:
        return None
    method = getattr(root, "method", None)
    if not method:
        return None
    params = getattr(root, "params", None)
    if hasattr(params, "model_dump"):
        params = params.model_dump(mode="json")
    elif params is None:
        params = {}
    elif not isinstance(params, dict):
        params = {"value": str(params)}
    return str(method), params


class MCPEventBus:
    """进程内MCP事件总线(订阅者异常隔离)"""

    def __init__(self) -> None:
        self._subscribers: List[EventSubscriber] = []
        self._pending: set[asyncio.Task] = set()

    def subscribe(self, subscriber: EventSubscriber) -> None:
        """注册订阅者(重复注册幂等)

        Args:
            subscriber: 订阅者
        """
        if subscriber not in self._subscribers:
            self._subscribers.append(subscriber)

    def unsubscribe(self, subscriber: EventSubscriber) -> None:
        """注销订阅者(不存在时忽略)

        Args:
            subscriber: 订阅者
        """
        if subscriber in self._subscribers:
            self._subscribers.remove(subscriber)

    def publish_notification(self, server_name: str, message: Any) -> None:
        """发布一条服务端通知(非通知消息静默忽略,不阻塞调用方)

        Args:
            server_name: 服务端名称
            message: 消息内容
        """
        extracted = extract_notification(message)
        if extracted is None:
            return
        self.publish(server_name, *extracted)

    def publish(self, server_name: str, method: str, payload: Dict[str, Any]) -> None:
        """异步扇出通知到所有订阅者(每条一个后台任务)

        Args:
            server_name: 服务端名称
            method: HTTP 方法
            payload: 载荷数据
        """
        if not self._subscribers:
            return
        try:
            task = asyncio.create_task(self._fanout(server_name, method, payload))
        except RuntimeError:
            logger.debug("No running event loop, MCP notification dropped")
            return
        self._pending.add(task)
        task.add_done_callback(self._pending.discard)

    async def _fanout(self, server_name: str, method: str, payload: Dict[str, Any]) -> None:
        """并发调用订阅者,单个异常不中断(失败仅记录)"""
        for subscriber in list(self._subscribers):
            try:
                await subscriber(server_name, method, payload)
            except Exception as e:
                logger.warning(f"MCP event subscriber handling failed (isolated): {e}")

    async def drain(self) -> None:
        """等待当前待分发任务完成(测试/关闭时使用)"""
        if self._pending:
            await asyncio.gather(*list(self._pending), return_exceptions=True)


_BUS: Optional[MCPEventBus] = None


def get_mcp_event_bus() -> MCPEventBus:
    """获取进程级MCP事件总线单例"""
    global _BUS
    if _BUS is None:
        _BUS = MCPEventBus()
    return _BUS