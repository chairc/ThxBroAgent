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

"""MCP 工具轮询统计采集器端口。"""
from __future__ import annotations
from typing import Protocol, runtime_checkable


@runtime_checkable
class IPollStatsCollector(Protocol):
    """轮询统计抽象；实现见 infrastructure.observability.poll_stats"""

    def record_invoke(self, tool_name: str, is_pending: bool) -> None:
        """记录一次工具调用

        Args:
            tool_name: 工具名
            is_pending: 是否处于轮询等待状态
        """
        ...

    def record_backoff_trigger(self, tool_name: str, level: int) -> None:
        """记录一次退避触发

        Args:
            tool_name: 工具名
            level: 退避级别
        """
        ...

    def record_async_task(self, tool_name: str) -> None:
        """记录一次异步任务

        Args:
            tool_name: 工具名
        """
        ...

    def snapshot(self) -> dict:
        """返回当前统计快照

        Returns:
            dict: 统计快照
        """
        ...

    def reset(self) -> None:
        """重置统计"""
        ...
