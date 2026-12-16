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

"""幂等工具调用去重注册表端口。"""
from __future__ import annotations
from typing import Any, Optional, Protocol, runtime_checkable


@runtime_checkable
class IIdempotentToolRegistry(Protocol):
    """幂等工具去重抽象；实现见 infrastructure.storage.idempotent_tool_registry"""

    def is_dedupable(self, tool_name: str, function_args: dict) -> bool:
        """判断工具调用是否参与幂等去重

        Args:
            tool_name: 工具名
            function_args: 工具调用参数

        Returns:
            bool: 可去重返回 True
        """
        ...

    async def get(self, session_id: str, tool_name: str, function_args: dict) -> Optional[Any]:
        """查询幂等调用的缓存结果

        Args:
            session_id: 会话 ID
            tool_name: 工具名
            function_args: 工具调用参数

        Returns:
            Any | None: 命中返回结果，否则 None
        """
        ...

    async def set(self, session_id: str, tool_name: str, function_args: dict, result: Any) -> None:
        """写入幂等调用结果

        Args:
            session_id: 会话 ID
            tool_name: 工具名
            function_args: 工具调用参数
            result: 工具执行结果
        """
        ...
