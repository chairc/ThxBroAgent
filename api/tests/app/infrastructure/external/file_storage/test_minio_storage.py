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

"""MinIO 适配器测试(注入 fake boto3 客户端)。"""
from io import BytesIO

import pytest
from botocore.exceptions import ClientError

from app.infrastructure.external.file_storage.minio_file_storage import MinioFileStorage


class FakeBody:
    def __init__(self, data: bytes) -> None:
        self._data = data

    def read(self) -> bytes:
        return self._data


class FakeS3Client:
    def __init__(self, missing_bucket: bool = True, create_error: Exception | None = None) -> None:
        self.missing_bucket = missing_bucket
        self.create_error = create_error
        self.head_calls = 0
        self.created = []
        self.puts = []
        self.objects = {}
        self.presign_calls = []

    def head_bucket(self, Bucket):
        self.head_calls += 1
        if self.missing_bucket:
            raise ClientError({"Error": {"Code": "404", "Message": "Not Found"}}, "HeadBucket")
        return {}

    def create_bucket(self, **kwargs):
        if self.create_error:
            raise self.create_error
        self.created.append(kwargs)
        self.missing_bucket = False
        return {}

    def put_object(self, **kwargs):
        self.puts.append(kwargs)
        self.objects[(kwargs["Bucket"], kwargs["Key"])] = kwargs["Body"]

    def get_object(self, Bucket, Key):
        return {"Body": FakeBody(self.objects[(Bucket, Key)])}

    def generate_presigned_url(self, operation, Params, ExpiresIn):
        self.presign_calls.append((operation, Params, ExpiresIn))
        return "https://minio.example.com/presigned"


@pytest.mark.asyncio
async def test_upload_creates_bucket_once_and_presigns(uow_factory, repo, make_settings, make_upload_file):
    fake = FakeS3Client()
    storage = MinioFileStorage(
        "test-bucket", uow_factory, settings=make_settings(),
        client=fake, presign_client=fake,
    )

    file = await storage.upload_file(make_upload_file(b"hello", "a.txt"), file_id="fid-1")
    assert file.key.endswith("fid-1.txt")
    assert fake.head_calls == 1
    assert fake.created[0]["Bucket"] == "test-bucket"
    put = fake.puts[0]
    assert put["Bucket"] == "test-bucket"
    assert put["ContentType"] == "text/plain"

    await storage.upload_file(make_upload_file(b"world", "b.txt"), file_id="fid-2")
    assert fake.head_calls == 1

    stream, _ = await storage.download_file("fid-1")
    assert stream.read() == b"hello"

    url = await storage.get_download_url("fid-1")
    assert url == "https://minio.example.com/presigned"
    operation, params, expires = fake.presign_calls[0]
    assert operation == "get_object"
    assert params["Bucket"] == "test-bucket"
    assert "attachment" in params["ResponseContentDisposition"]
    assert expires == 120


@pytest.mark.asyncio
async def test_auto_create_disabled_raises(uow_factory, make_settings, make_upload_file):
    storage = MinioFileStorage(
        "test-bucket", uow_factory,
        settings=make_settings(oss_auto_create_bucket=False),
        client=FakeS3Client(), presign_client=FakeS3Client(),
    )
    with pytest.raises(RuntimeError, match="未开启自动创建"):
        await storage.upload_file(make_upload_file(b"x"), file_id="fid-1")


@pytest.mark.asyncio
async def test_already_owned_bucket_is_tolerated(uow_factory, make_settings, make_upload_file):
    error = ClientError({"Error": {"Code": "BucketAlreadyOwnedByYou"}}, "CreateBucket")
    fake = FakeS3Client(create_error=error)
    storage = MinioFileStorage(
        "test-bucket", uow_factory, settings=make_settings(),
        client=fake, presign_client=fake,
    )
    await storage.upload_file(make_upload_file(b"x"), file_id="fid-1")
    assert fake.puts
