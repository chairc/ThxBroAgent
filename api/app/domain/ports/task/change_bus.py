#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""自动化任务排程变更事件总线(领域端口)

多API副本各自维护内存调度器,任务CRUD只在处理请求的副本上生效。
通过该端口广播"任务已变更/删除"事件,让所有副本按DB最新状态重排本地job;
周期性全量对账作为事件丢失/重连的兜底。
"""
from dataclasses import dataclass
from typing import AsyncIterator, Protocol


@dataclass(frozen=True)
class TaskChangeEvent:
    """任务排程变更事件"""
    task_id: str
    action: str  # upsert(新增/更新/启用) | delete(删除/停用)


class TaskChangeBus(Protocol):
    """任务变更事件总线协议(基础设施提供Redis Pub/Sub实现)"""

    async def publish(self, event: TaskChangeEvent) -> None:
        """发布任务排程变更事件

        Args:
            event: 任务变更事件
        """
        ...

    def subscribe(self) -> AsyncIterator[TaskChangeEvent]:
        """订阅任务变更事件(异步迭代器,断线自动重连)"""
        ...
