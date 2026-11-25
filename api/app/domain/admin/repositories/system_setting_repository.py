#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""系统设置仓储协议"""
from abc import ABC, abstractmethod
from typing import Any, Dict, List


class ISystemSettingRepository(ABC):
    """系统设置仓储接口"""

    @abstractmethod
    async def get_all(self) -> Dict[str, Any]:
        """查询全部系统设置
        """
        ...

    @abstractmethod
    async def upsert_many(self, values: Dict[str, Any], updated_by: str | None = None) -> None:
        """批量新增或更新记录

        Args:
            values: 字段键值对
            updated_by: 参数
        """
        ...

    @abstractmethod
    async def delete_many(self, keys: List[str]) -> int:
        """批量删除系统设置

        Args:
            keys: 参数
        """
        ...
