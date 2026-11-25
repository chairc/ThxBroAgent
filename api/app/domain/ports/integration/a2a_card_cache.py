#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""A2A Agent Card 缓存端口（加载/保存/失效 Agent 卡片）。"""
from __future__ import annotations
from typing import Protocol, runtime_checkable


@runtime_checkable
class IA2ACardCache(Protocol):
    """A2A 卡片缓存抽象；实现见 infrastructure.storage.a2a_card_cache

    方法以 ``prompt_cache`` 为参数而非自身持有，保持与既有自由函数签名一致，
    便于适配器直接转发。
    """

    async def load(self, prompt_cache: object) -> dict:
        """加载 A2A Agent Card 缓存

        Args:
            prompt_cache: 会话级提示词缓存实现

        Returns:
            dict: Agent Card 映射；无缓存时为空字典
        """
        ...

    async def save(self, prompt_cache: object, cards: dict) -> None:
        """保存 A2A Agent Card 缓存

        Args:
            prompt_cache: 会话级提示词缓存实现
            cards: Agent Card 映射
        """
        ...

    async def invalidate(self, prompt_cache: object) -> None:
        """失效 A2A Agent Card 缓存

        Args:
            prompt_cache: 会话级提示词缓存实现
        """
        ...
