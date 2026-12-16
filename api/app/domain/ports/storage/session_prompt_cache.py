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

"""会话级提示词缓存端口（MCP/Skills/A2A 提示词 L1 内存 + L2 Redis 持久化）。"""
from __future__ import annotations
from typing import Optional, Protocol, runtime_checkable


@runtime_checkable
class ISessionPromptCache(Protocol):
    """会话级提示词缓存抽象；实现见 infrastructure.storage.session_prompt_cache"""

    @property
    def enabled(self) -> bool:
        """缓存是否启用

        Returns:
            bool: 启用返回 True
        """
        ...

    async def get(self, session_id: str, prompt_type: str, key: str, l1_ttl_seconds: int = 0) -> Optional[str]:
        """读取会话级提示词缓存

        Args:
            session_id: 会话 ID
            prompt_type: 提示词类别，如 mcp/skills/a2a
            key: 缓存键
            l1_ttl_seconds: L1 内存 TTL；0 表示使用默认值

        Returns:
            str | None: 命中返回缓存内容，否则 None
        """
        ...

    async def set(self, session_id: str, prompt_type: str, key: str, value: str, l1_ttl_seconds: int = 0) -> None:
        """写入会话级提示词缓存

        Args:
            session_id: 会话 ID
            prompt_type: 提示词类别
            key: 缓存键
            value: 缓存内容
            l1_ttl_seconds: L1 内存 TTL；0 表示使用默认值
        """
        ...

    async def delete(self, session_id: str, prompt_type: str, key: str) -> None:
        """删除单条提示词缓存

        Args:
            session_id: 会话 ID
            prompt_type: 提示词类别
            key: 缓存键
        """
        ...

    async def clear_session(self, session_id: str) -> None:
        """清空会话的全部提示词缓存

        Args:
            session_id: 会话 ID
        """
        ...

    async def clear_type(self, session_id: str, prompt_type: str) -> None:
        """清空会话指定类别的提示词缓存

        Args:
            session_id: 会话 ID
            prompt_type: 提示词类别
        """
        ...
