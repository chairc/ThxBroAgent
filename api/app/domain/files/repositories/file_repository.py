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

"""文件仓储端口。

抽象文件元数据的持久化操作。
"""
from typing import Protocol, Optional

from app.domain.files.models.file import File


class FileRepository(Protocol):
    """文件模型数据仓库"""

    async def save(self, file: File) -> None:
        """保存文件

        Args:
            file: 参数
        """
        ...

    async def get_by_id(self, file_id: str) -> Optional[File]:
        """按 ID 查询文件

        Args:
            file_id: 参数
        """
        ...

    async def delete(self, file_id: str) -> None:
        """按 ID 删除文件元数据

        Args:
            file_id: 文件 ID
        """
        ...
