#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""异步句柄注册表端口（跨副本异步任务句柄绑定与认领）。"""
from __future__ import annotations
from typing import Protocol, runtime_checkable


@runtime_checkable
class IAsyncHandleRegistry(Protocol):
    """异步句柄注册表抽象；实现见 infrastructure.storage.async_handle_registry"""

    async def bind(self, task_id: str, session_id: str) -> None:
        """绑定异步任务句柄与所属会话

        Args:
            task_id: 异步任务标识
            session_id: 所属会话 ID
        """
        ...

    async def claim(self, task_id: str) -> str | None:
        """原子认领异步任务句柄

        Args:
            task_id: 异步任务标识

        Returns:
            str | None: 认领成功返回会话 ID；已被认领或不存在返回 None
        """
        ...

    async def session_pending(self, session_id: str) -> list[str]:
        """列出会话下尚未回收的异步句柄

        Args:
            session_id: 会话 ID

        Returns:
            list[str]: 待回收的 task_id 列表
        """
        ...

    async def exists(self, task_id: str) -> bool:
        """判断异步任务句柄是否仍存在

        Args:
            task_id: 异步任务标识

        Returns:
            bool: 存在返回 True
        """
        ...

    async def drop(self, task_id: str) -> None:
        """删除异步任务句柄

        Args:
            task_id: 异步任务标识
        """
        ...
