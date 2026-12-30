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

"""文件库应用服务。

编排文件库树节点的创建、查询、重命名、移动与删除；所有写操作通过
uow_factory 创建独立工作单元，归属与权限校验在本服务内完成。
本模块为门面：节点/内容/共享/配额职责拆分到 `library/` 子包 Mixin，共享常量与
纯函数位于 `library/normalization.py`，对外保持原导入路径、类名与方法签名。
"""
from __future__ import annotations

from typing import Callable

from app.application.drive.library.access import DriveAccessMixin
from app.application.drive.library.content import DriveContentMixin
from app.application.drive.library.entries import DriveEntriesMixin
from app.application.drive.library.normalization import (  # noqa: F401 兼容再导出
    MAX_CONTENT_CHARS,
    MAX_ENTRY_NAME_LENGTH,
    MAX_INDEX_CHARS,
    MAX_SEARCH_LIMIT,
    PUBLIC_LINK_RATE_LIMIT_PER_MINUTE,
    TEXT_FORMAT_CONFIG,
    normalize_entry_name,
    normalize_utc,
    resolve_content_kind,
)
from app.application.drive.library.quota import DriveQuotaMixin
from app.application.drive.library.sharing import DriveSharingMixin
from app.domain.ports.storage.file_storage import FileStorage
from app.domain.ports.storage.uow import IUnitOfWork


class DriveService(
        DriveEntriesMixin,
        DriveContentMixin,
        DriveSharingMixin,
        DriveQuotaMixin,
        DriveAccessMixin,
):
    """文件库服务"""

    def __init__(
            self,
            uow_factory: Callable[[], IUnitOfWork],
            file_storage: FileStorage,
    ) -> None:
        """构造函数

        Args:
            uow_factory: 工作单元工厂
            file_storage: 对象存储适配器
        """
        self._uow_factory = uow_factory
        self._file_storage = file_storage
