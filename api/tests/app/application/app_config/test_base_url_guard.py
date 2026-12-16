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

"""模型 Base URL 安全校验单元测试。

覆盖私网/回环/链路本地拒绝、协议与主机校验、DNS 解析到私网拒绝、
解析失败与开关放开。
"""
import pytest

from app.application.app_config.catalog import base_url_guard
from app.application.app_config.catalog.base_url_guard import (
    UnsafeBaseURLError,
    validate_base_url,
)


@pytest.mark.asyncio
@pytest.mark.parametrize("url", [
    "http://127.0.0.1:8000",
    "http://10.0.0.8/v1",
    "http://192.168.1.10",
    "http://172.16.0.2",
    "http://169.254.1.1",
    "http://[::1]:8080",
    "http://0.0.0.0",
])
async def test_private_and_loopback_addresses_rejected(url):
    with pytest.raises(UnsafeBaseURLError):
        await validate_base_url(url)


@pytest.mark.asyncio
async def test_invalid_scheme_or_host_rejected():
    with pytest.raises(UnsafeBaseURLError):
        await validate_base_url("ftp://api.example.com")
    with pytest.raises(UnsafeBaseURLError):
        await validate_base_url("https://")


@pytest.mark.asyncio
async def test_public_ip_passes():
    assert await validate_base_url("https://8.8.8.8/v1") == "https://8.8.8.8/v1"


@pytest.mark.asyncio
async def test_allow_private_switch_bypasses_guard():
    assert await validate_base_url("http://127.0.0.1:11434", allow_private=True) == (
        "http://127.0.0.1:11434"
    )


@pytest.mark.asyncio
async def test_dns_resolving_to_private_rejected(monkeypatch):
    async def _fake_resolve(host: str):
        return ["10.1.2.3"]

    monkeypatch.setattr(base_url_guard, "_resolve_host", _fake_resolve)
    with pytest.raises(UnsafeBaseURLError):
        await validate_base_url("https://internal.example.com/v1")


@pytest.mark.asyncio
async def test_dns_resolving_to_public_passes(monkeypatch):
    async def _fake_resolve(host: str):
        return ["93.184.216.34"]

    monkeypatch.setattr(base_url_guard, "_resolve_host", _fake_resolve)
    assert await validate_base_url("https://api.example.com/v1") == "https://api.example.com/v1"


@pytest.mark.asyncio
async def test_dns_failure_rejected(monkeypatch):
    async def _fake_resolve(host: str):
        raise OSError("dns failure")

    monkeypatch.setattr(base_url_guard, "_resolve_host", _fake_resolve)
    with pytest.raises(UnsafeBaseURLError):
        await validate_base_url("https://unknown.invalid")
