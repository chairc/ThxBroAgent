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

"""VNC 连接状态跟踪端口。"""
from __future__ import annotations
from typing import Protocol, runtime_checkable


@runtime_checkable
class IVNCStatusTracker(Protocol):
    """VNC 状态跟踪抽象；实现见 infrastructure.storage.vnc_status_tracker"""

    async def set_connected(self, session_id: str, connected: bool) -> None:
        """设置会话的 VNC 连接状态

        Args:
            session_id: 会话 ID
            connected: 是否已连接
        """
        ...

    def is_connected(self, session_id: str) -> bool:
        """判断会话是否已连接 VNC

        Args:
            session_id: 会话 ID

        Returns:
            bool: 已连接返回 True
        """
        ...

    async def clear(self, session_id: str) -> None:
        """清除会话的 VNC 状态

        Args:
            session_id: 会话 ID
        """
        ...
