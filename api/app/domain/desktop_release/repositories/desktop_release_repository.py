#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""桌面端发布记录仓储协议(AV轮版本管理)"""
from abc import ABC, abstractmethod
from typing import List, Optional

from app.domain.desktop_release.models.desktop_release import DesktopRelease


class IDesktopReleaseRepository(ABC):
    """桌面端发布记录仓储接口"""

    @abstractmethod
    async def save(self, release: DesktopRelease) -> None:
        """保存桌面端发布记录

        Args:
            release: 参数
        """
        ...

    @abstractmethod
    async def get_latest(self) -> Optional[DesktopRelease]:
        """读取最新记录
        """
        ...

    @abstractmethod
    async def get_by_version(self, version: str) -> Optional[DesktopRelease]:
        """按版本查询记录

        Args:
            version: 参数
        """
        ...

    @abstractmethod
    async def list_all(self, limit: int = 50) -> List[DesktopRelease]:
        """查询全部桌面端发布记录

        Args:
            limit: 返回数量上限
        """
        ...

    @abstractmethod
    async def get_by_id(self, release_id: str) -> Optional[DesktopRelease]:
        """按 ID 查询桌面端发布记录

        Args:
            release_id: 参数
        """
        ...

    @abstractmethod
    async def delete(self, release_id: str) -> int:
        """删除桌面端发布记录

        Args:
            release_id: 参数
        """
        ...
