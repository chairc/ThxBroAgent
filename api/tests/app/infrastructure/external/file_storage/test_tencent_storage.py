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

"""腾讯 COS 适配器测试(注入 fake COS 客户端)。"""
import pytest

from app.infrastructure.external.file_storage.tencent_cos_file_storage import TencentCosFileStorage


class FakeBody:
    def __init__(self, data: bytes) -> None:
        self._data = data

    def get_raw_stream(self):
        class _Stream:
            def __init__(self, data: bytes) -> None:
                self._data = data

            def read(self) -> bytes:
                return self._data

        return _Stream(self._data)


class FakeCosClient:
    def __init__(self) -> None:
        self.puts = []
        self.objects = {}
        self.presign_calls = []

    def put_object(self, **kwargs):
        self.puts.append(kwargs)
        self.objects[(kwargs["Bucket"], kwargs["Key"])] = kwargs["Body"].read()

    def get_object(self, Bucket, Key):
        return {"Body": FakeBody(self.objects[(Bucket, Key)])}

    def get_presigned_download_url(self, **kwargs):
        self.presign_calls.append(kwargs)
        return "https://cos.example.com/presigned"


@pytest.mark.asyncio
async def test_upload_download_and_presign(uow_factory, make_settings, make_upload_file):
    fake = FakeCosClient()
    storage = TencentCosFileStorage(
        "bucket-1250000000", uow_factory,
        settings=make_settings(oss_provider="tencent_cos"),
        client=fake,
    )

    file = await storage.upload_file(make_upload_file(b"hello", "a.txt"), file_id="fid-1")
    assert file.key.endswith("fid-1.txt")
    put = fake.puts[0]
    assert put["Bucket"] == "bucket-1250000000"
    assert put["ContentType"] == "text/plain"

    stream, _ = await storage.download_file("fid-1")
    assert stream.read() == b"hello"

    url = await storage.get_download_url("fid-1")
    assert url == "https://cos.example.com/presigned"
    call = fake.presign_calls[0]
    assert call["Expired"] == 120
    assert "attachment" in call["Params"]["response-content-disposition"]
