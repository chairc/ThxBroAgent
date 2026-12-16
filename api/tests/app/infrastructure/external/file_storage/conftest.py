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

"""对象存储适配器测试公共夹具。"""
from io import BytesIO
from typing import Optional

import pytest
from fastapi import UploadFile

from app.core.config import Settings
from app.domain.files.models.file import File


class FakeFileRepository:
    """内存文件仓库"""

    def __init__(self) -> None:
        self.files: dict[str, File] = {}

    async def save(self, file: File) -> None:
        self.files[file.id] = file

    async def get_by_id(self, file_id: str) -> Optional[File]:
        return self.files.get(file_id)


class FakeUow:
    """最小工作单元"""

    def __init__(self, repo: FakeFileRepository) -> None:
        self.file = repo

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False


@pytest.fixture()
def repo() -> FakeFileRepository:
    return FakeFileRepository()


@pytest.fixture()
def uow_factory(repo: FakeFileRepository):
    return lambda: FakeUow(repo)


@pytest.fixture()
def make_settings():
    def _make(**overrides) -> Settings:
        data = {
            "env": "development",
            "oss_provider": "minio",
            "oss_bucket": "test-bucket",
            "oss_key_prefix": "files",
            "oss_access_key": "ak",
            "oss_secret_key": "sk",
            "oss_endpoint": "http://minio:9000",
            "oss_public_endpoint": "http://localhost:9000",
            "oss_presign_expires_seconds": 120,
            "oss_upload_timeout_seconds": 5,
        }
        data.update(overrides)
        return Settings(**data)

    return _make


def make_upload(content: bytes, filename: str = "demo.txt", content_type: str = "text/plain") -> UploadFile:
    """构造 FastAPI UploadFile

    Args:
        content: 文件字节
        filename: 文件名
        content_type: MIME

    Returns:
        UploadFile
    """
    return UploadFile(
        file=BytesIO(content),
        filename=filename,
        size=len(content),
        headers={"content-type": content_type},
    )


@pytest.fixture()
def make_upload_file():
    return make_upload
