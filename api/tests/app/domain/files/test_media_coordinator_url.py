#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""媒体协调器上传后返回预签名 URL 单元测试。"""
from io import BytesIO
from types import SimpleNamespace

import pytest

from app.domain.files.media.media_coordinator import MediaCoordinator
from app.domain.files.models.file import File


class FakeStorage:
    def __init__(self) -> None:
        self.uploaded = []

    async def upload_file(self, upload_file, file_id: str = ""):
        self.uploaded.append(upload_file.filename)
        return File(id="fid-1", filename=upload_file.filename or "image.png", key="files/2026/11/23/fid-1.png")

    async def get_download_url(self, file_id: str) -> str:
        return f"https://presigned.example.com/{file_id}"


@pytest.mark.asyncio
async def test_image_upload_returns_presigned_url():
    storage = FakeStorage()
    runner = SimpleNamespace(_file_storage=storage, _browser=None)
    coordinator = MediaCoordinator(runner)

    url = await coordinator.upload_image_bytes_to_storage(b"png-bytes", ext="png")
    assert url == "https://presigned.example.com/fid-1"
    assert storage.uploaded
