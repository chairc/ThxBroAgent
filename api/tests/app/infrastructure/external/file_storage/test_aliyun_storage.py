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

"""阿里云 OSS 适配器测试(注入 fake oss2 Bucket)。"""
import pytest

from app.infrastructure.external.file_storage.aliyun_oss_file_storage import AliyunOssFileStorage


class FakeOssBucket:
    def __init__(self) -> None:
        self.puts = []
        self.objects = {}
        self.sign_calls = []

    def put_object(self, key, data, headers=None):
        self.puts.append((key, data, headers))
        self.objects[key] = data

    def get_object(self, key):
        return _FakeOssObject(self.objects[key])

    def sign_url(self, method, key, expires, params=None, slash_safe=False):
        self.sign_calls.append((method, key, expires, params, slash_safe))
        return "https://oss.example.com/presigned"


class _FakeOssObject:
    def __init__(self, data: bytes) -> None:
        self._data = data

    def read(self) -> bytes:
        return self._data


@pytest.mark.asyncio
async def test_upload_download_and_presign(uow_factory, make_settings, make_upload_file):
    fake = FakeOssBucket()
    storage = AliyunOssFileStorage(
        "bucket", uow_factory,
        settings=make_settings(oss_provider="aliyun_oss"),
        bucket_client=fake,
    )

    file = await storage.upload_file(make_upload_file(b"hello", "a.txt"), file_id="fid-1")
    assert file.key.endswith("fid-1.txt")
    key, data, headers = fake.puts[0]
    assert data == b"hello"
    assert headers["Content-Type"] == "text/plain"

    stream, _ = await storage.download_file("fid-1")
    assert stream.read() == b"hello"

    url = await storage.get_download_url("fid-1")
    assert url == "https://oss.example.com/presigned"
    method, key, expires, params, slash_safe = fake.sign_calls[0]
    assert method == "GET"
    assert expires == 120
    assert "attachment" in params["response-content-disposition"]
    assert slash_safe is True
