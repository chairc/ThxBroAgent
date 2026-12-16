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

"""会话上下文溢出注册表端口。"""
from __future__ import annotations
from typing import Any, Optional, Protocol, runtime_checkable


@runtime_checkable
class ISessionSpillRegistry(Protocol):
    """上下文溢出注册表抽象；实现见 infrastructure.storage.context_spill_registry"""

    async def allocate_seq(self, session_id: str) -> int:
        """为会话分配下一个溢出序号

        Args:
            session_id: 会话 ID

        Returns:
            int: 递增序号
        """
        ...

    async def save(self, session_id: str, record: Any) -> str:
        """保存一条上下文溢出记录

        Args:
            session_id: 会话 ID
            record: 溢出记录内容

        Returns:
            str: 记录句柄
        """
        ...

    async def fetch(self, session_id: str, handle: str) -> Optional[Any]:
        """按句柄读取溢出记录

        Args:
            session_id: 会话 ID
            handle: 记录句柄

        Returns:
            Any | None: 记录内容；不存在返回 None
        """
        ...

    async def list_records(self, session_id: str) -> list:
        """列出会话的全部溢出记录

        Args:
            session_id: 会话 ID

        Returns:
            list: 记录列表
        """
        ...
