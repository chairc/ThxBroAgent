#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""消息队列端口。

抽象消息生产与消费，隔离 Redis Stream 等具体实现。
"""
from typing import Protocol, Any, Tuple


class MessageQueue(Protocol):
    """消息队列协议"""

    async def put(self, message: Any) -> str:
        """写入一条消息

        Args:
            message: 消息内容

        Returns:
            str: 消息 ID
        """
        ...

    async def get(self, start_id: str = None, block_ms: int = None) -> Tuple[str, Any]:
        """读取一条消息，可阻塞等待

        Args:
            start_id: 起始消息 ID；None 表示从头读取
            block_ms: 阻塞毫秒数；None 表示不阻塞

        Returns:
            tuple[str, Any]: (消息 ID, 消息内容)
        """
        ...

    async def pop(self) -> Tuple[str, Any]:
        """获取并移除消息队列中的第一条消息"""
        ...

    async def clear(self) -> None:
        """清空消息队列中的所有消息"""
        ...

    async def is_empty(self) -> bool:
        """判断消息队列是否为空"""
        ...

    async def size(self) -> int:
        """获取消息队列的长度"""
        ...

    async def delete_message(self, message_id: str) -> bool:
        """删除指定消息

        Args:
            message_id: 消息 ID

        Returns:
            bool: 删除成功返回 True
        """
