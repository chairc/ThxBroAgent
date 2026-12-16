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