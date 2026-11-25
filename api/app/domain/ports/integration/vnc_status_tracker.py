#!/usr/bin/env python
# -*- coding: utf-8 -*-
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
