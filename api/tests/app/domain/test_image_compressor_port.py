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

"""图片压缩端口注入后的 view_image / 用户图片附件回归测试。"""
from io import BytesIO
from types import SimpleNamespace

import pytest

from app.domain.agents.tools.file import FileTool
from app.domain.files.delivery.delivery_coordinator import DeliveryCoordinator


class _FakeCompressor:
    """图片压缩端口替身"""

    def __init__(self) -> None:
        self.calls: list = []

    def compress_image_to_data_url(self, raw: bytes) -> str:
        self.calls.append(raw)
        return "data:image/jpeg;base64,QUJD"


class _FakeSandbox:
    """view_image 所需的最小沙箱替身"""

    async def get_file_size(self, path: str) -> int:
        return 3

    async def download_file(self, path: str):
        return BytesIO(b"raw")


class _FakeFileStorage:
    """附件下载替身"""

    async def download_file(self, file_id: str):
        return BytesIO(b"raw"), {}


@pytest.mark.asyncio
async def test_view_image_uses_injected_compressor() -> None:
    """注入压缩器时返回图片契约数据"""
    compressor = _FakeCompressor()
    tool = FileTool(_FakeSandbox(), image_compressor=compressor)

    result = await tool.view_image("a.png")

    assert result.success is True
    assert result.data["images"][0]["mime_type"] == "image/jpeg"
    assert compressor.calls == [b"raw"]


@pytest.mark.asyncio
async def test_view_image_without_compressor_degrades() -> None:
    """未注入压缩器时明确失败，不引用基础设施实现"""
    result = await FileTool(_FakeSandbox()).view_image("a.png")

    assert result.success is False
    assert "压缩" in result.message


@pytest.mark.asyncio
async def test_message_image_parts_skip_without_compressor() -> None:
    """未注入压缩器时跳过用户图片附件，不下载"""
    runner = SimpleNamespace(
        _llm=SimpleNamespace(supports_images=True),
        _image_compressor=None,
    )
    event = SimpleNamespace(attachments=[
        SimpleNamespace(id="f1", filename="a.png", mime_type="image/png"),
    ])

    images = await DeliveryCoordinator(runner).build_message_image_parts(event)

    assert images == []


@pytest.mark.asyncio
async def test_message_image_parts_use_injected_compressor() -> None:
    """注入压缩器时构建 AttachmentImage"""
    compressor = _FakeCompressor()
    runner = SimpleNamespace(
        _llm=SimpleNamespace(supports_images=True),
        _image_compressor=compressor,
        _file_storage=_FakeFileStorage(),
    )
    event = SimpleNamespace(attachments=[
        SimpleNamespace(id="f1", filename="a.png", mime_type="image/png"),
    ])

    images = await DeliveryCoordinator(runner).build_message_image_parts(event)

    assert len(images) == 1
    assert images[0].name == "a.png"
    assert images[0].data_url.startswith("data:image/jpeg")
    assert compressor.calls == [b"raw"]
