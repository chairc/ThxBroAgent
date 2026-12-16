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

"""FileService 下载地址委托单元测试。"""
import pytest

from app.application.files.service import FileService


class FakeStorage:
    def __init__(self) -> None:
        self.calls = []

    async def get_download_url(self, file_id: str) -> str:
        self.calls.append(file_id)
        return f"https://presigned.example.com/{file_id}"


@pytest.mark.asyncio
async def test_get_download_url_delegates_to_storage():
    storage = FakeStorage()
    service = FileService(uow_factory=lambda: None, file_storage=storage)

    url = await service.get_download_url("fid-1")
    assert url == "https://presigned.example.com/fid-1"
    assert storage.calls == ["fid-1"]
