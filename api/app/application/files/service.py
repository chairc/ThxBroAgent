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

"""文件应用服务

处理文件上传、元数据查询、下载地址生成与同步状态维护。
"""
from typing import Tuple, BinaryIO, Callable

from fastapi import UploadFile

from app.application.errors.exceptions import NotFoundError
from app.domain.ports.storage.file_storage import FileStorage
from app.domain.files.models.file import File
from app.domain.ports.storage.uow import IUnitOfWork
from app.core.i18n import localized


class FileService:
    """文件系统服务"""

    def __init__(
            self,
            uow_factory: Callable[[], IUnitOfWork],
            file_storage: FileStorage,
    ) -> None:
        """构造函数，完成文件服务的初始化"""
        self.file_storage = file_storage
        self._uow_factory = uow_factory

    async def upload_file(self, upload_file: UploadFile) -> File:
        """将传递的文件上传到对象存储并记录上传数据

        Args:
            upload_file: 上传文件
        """
        return await self.file_storage.upload_file(upload_file=upload_file)

    async def get_file_info(self, file_id: str) -> File:
        """根据传递的文件id获取文件信息

        Args:
            file_id: 文件 ID
        """
        # UoW并发安全: 每次创建独立UoW实例,避免共享实例在并发查询时session状态错乱
        # (与 AgentTaskRunner / 对象存储适配器 保持一致)
        async with self._uow_factory() as uow:
            file = await uow.file.get_by_id(file_id)
        if not file:
            raise NotFoundError(localized("The file [{file_id}] does not exist", file_id=file_id))
        return file

    async def download_file(self, file_id: str) -> Tuple[BinaryIO, File]:
        """根据传递的文件id下载文件

        Args:
            file_id: 文件 ID
        """
        return await self.file_storage.download_file(file_id)

    async def get_download_url(self, file_id: str) -> str:
        """解析文件在对象存储上的浏览器直链

        供前端导航下载直连对象存储,绕开API中转(根治大文件代理下载504)。
        不可直连(未同步/URL乱码)时抛422,调用方应回退 download_file 代理下载。

        Args:
            file_id: 文件 ID
        """
        return await self.file_storage.get_download_url(file_id)