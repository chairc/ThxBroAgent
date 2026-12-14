#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""云空间配额端口。

供知识库等跨业务域写入在落库前校验配额、落库后累加用量；
实现由应用层 DriveService 提供，经组合根注入。
"""
from typing import Protocol


class StorageQuotaPort(Protocol):
    """云空间配额与用量协议"""

    async def ensure_capacity(self, user_id: str, delta_bytes: int) -> None:
        """校验用户是否有足够云空间

        Args:
            user_id: 用户 ID
            delta_bytes: 预计新增字节

        Raises:
            QuotaExceededError: 超出配额
        """
        ...

    async def add_usage(self, user_id: str, delta_bytes: int) -> None:
        """累加用户用量

        Args:
            user_id: 用户 ID
            delta_bytes: 增量字节(可为负)
        """
        ...
