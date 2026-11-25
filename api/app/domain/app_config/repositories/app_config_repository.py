#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""配置仓储端口。

抽象运行时配置的读取与保存，隔离文件/数据库实现。
"""
from typing import Protocol, Optional

from app.domain.app_config.models.app_config import AppConfig


class AppConfigRepository(Protocol):
    """应用配置仓库"""

    def load(self) -> Optional[AppConfig]:
        """加载获取应用配置

        Raises:
            ServerRequestsError: 配置文件读取或解析失败
        """
        ...

    def save(self, app_config: AppConfig) -> None:
        """存储更新的应用配置

        Args:
            app_config: 应用配置

        Raises:
            ServerRequestsError: 配置文件写入失败
        """
        ...