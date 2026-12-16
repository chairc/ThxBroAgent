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
