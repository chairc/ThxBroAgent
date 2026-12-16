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

"""工具结果缓存端口（幂等工具结果去重）。"""
from __future__ import annotations
from typing import Any, Optional, Protocol, runtime_checkable


@runtime_checkable
class IToolResultCache(Protocol):
    """工具结果缓存抽象；实现见 infrastructure.storage.tool_cache"""

    def is_cacheable(self, tool_name: str, function_args: dict) -> bool:
        """判断工具调用是否可缓存

        Args:
            tool_name: 工具名
            function_args: 工具调用参数

        Returns:
            bool: 可缓存返回 True
        """
        ...

    async def get(self, session_id: str, tool_name: str, function_args: dict) -> Optional[Any]:
        """读取工具结果缓存

        Args:
            session_id: 会话 ID
            tool_name: 工具名
            function_args: 工具调用参数

        Returns:
            Any | None: 命中返回结果，否则 None
        """
        ...

    async def set(self, session_id: str, tool_name: str, function_args: dict, result: Any) -> None:
        """写入工具结果缓存

        Args:
            session_id: 会话 ID
            tool_name: 工具名
            function_args: 工具调用参数
            result: 工具执行结果
        """
        ...
