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

"""对象存储公共适配层测试(对象键/上传落库/下载/预签名/历史直链)。"""
import re
from io import BytesIO

import pytest

from app.domain.files.models.file import File
from app.infrastructure.external.file_storage.base import BaseObjectFileStorage


class DummyStorage(BaseObjectFileStorage):
    """仅实现原子操作的测试后端"""

    def __init__(self, bucket, uow_factory, settings) -> None:
        super().__init__(bucket, uow_factory, settings=settings)
        self.put_calls = []
        self.objects = {}

    def _put_object(self, key, data, content_type, metadata):
        self.put_calls.append((key, data, content_type, metadata))
        self.objects[key] = data

    def _get_object(self, key):
        return self.objects[key]

    def _presign_get(self, key, filename):
        return f"https://presigned.example.com/{key}?filename={filename}"


@pytest.mark.asyncio
async def test_upload_builds_dated_key_and_persists(uow_factory, repo, make_settings, make_upload_file):
    storage = DummyStorage("bucket", uow_factory, make_settings())
    file = await storage.upload_file(make_upload_file(b"hello", "报告.pdf"), file_id="fid-1")

    assert re.fullmatch(r"files/\d{4}/\d{2}/\d{2}/fid-1\.pdf", file.key)
    assert file.filename == "报告.pdf"
    assert file.size == 5
    assert repo.files["fid-1"].key == file.key
    key, data, content_type, metadata = storage.put_calls[0]
    assert data == b"hello"
    assert content_type == "text/plain"
    assert metadata["original-filename"]


@pytest.mark.asyncio
async def test_download_and_presign(uow_factory, repo, make_settings, make_upload_file):
    storage = DummyStorage("bucket", uow_factory, make_settings())
    file = await storage.upload_file(make_upload_file(b"abc", "a.txt"), file_id="fid-2")

    stream, meta = await storage.download_file("fid-2")
    assert stream.read() == b"abc"
    assert meta.id == "fid-2"

    url = await storage.get_download_url("fid-2")
    assert url.startswith("https://presigned.example.com/")
    assert file.key in url


@pytest.mark.asyncio
async def test_legacy_http_key_is_returned_as_is(uow_factory, repo, make_settings):
    storage = DummyStorage("bucket", uow_factory, make_settings())
    repo.files["legacy"] = File(id="legacy", filename="old.txt", key="https://old.example.com/a.txt")

    url = await storage.get_download_url("legacy")
    assert url == "https://old.example.com/a.txt"


@pytest.mark.asyncio
async def test_empty_prefix_has_no_leading_slash(uow_factory, make_settings, make_upload_file):
    storage = DummyStorage("bucket", uow_factory, make_settings(oss_key_prefix=""))
    file = await storage.upload_file(make_upload_file(b"x", "a.txt"), file_id="fid-3")
    assert not file.key.startswith("/")
    assert re.fullmatch(r"\d{4}/\d{2}/\d{2}/fid-3\.txt", file.key)
