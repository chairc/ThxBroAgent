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

"""对象存储端口。

抽象文件上传、下载与签名地址生成。
"""
from typing import Protocol, Tuple, BinaryIO

from fastapi import UploadFile

from app.domain.files.models.file import File


class FileStorage(Protocol):
    """文件存储桶协议"""

    async def upload_file(self, upload_file: UploadFile, file_id: str = "") -> File:
        """上传文件到对象存储

        Args:
            upload_file: FastAPI 上传文件对象
            file_id: 指定文件 id(可选,异步同步链路用于保持登记 id 一致)

        Returns:
            File: 文件元数据
        """
        ...

    async def download_file(self, file_id: str) -> Tuple[BinaryIO, File]:
        """从对象存储下载文件

        Args:
            file_id: 文件 ID

        Returns:
            tuple[BinaryIO, File]: 文件流与元数据

        Raises:
            NotFoundError: 文件记录不存在
            ValidationError: 文件未同步完成或对象键为空
            ServerRequestsError: 对象存储读取失败
        """
        ...

    async def get_download_url(self, file_id: str) -> str:
        """获取对象的浏览器直链

        Args:
            file_id: 文件 ID

        Returns:
            str: 可直连的下载地址

        Raises:
            NotFoundError: 文件记录不存在
            ValidationError: 不可直连（未同步 / 对象键为空），调用方应回退代理下载
            ServerRequestsError: 预签名地址生成失败
        """
        ...

    async def delete_object(self, key: str) -> None:
        """删除对象存储中的对象（幂等）

        Args:
            key: 对象键

        Raises:
            RuntimeError: 对象存储删除失败
        """
        ...

    async def health_check(self) -> str:
        """上传探针对象验证存储可用(部署冒烟用,不写业务表)

        Returns:
            str: 探针对象键
        """
        ...
