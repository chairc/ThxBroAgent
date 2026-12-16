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

"""对象存储适配器工厂选择与错误单元测试。"""
from types import SimpleNamespace

import pytest

import app.infrastructure.external.file_storage.factory as factory
from app.core.config import Settings


@pytest.fixture(autouse=True)
def _clear_cache():
    factory.get_file_storage.cache_clear()
    yield
    factory.get_file_storage.cache_clear()


def _settings(provider: str) -> Settings:
    data = {
        "env": "development",
        "oss_provider": provider,
        "oss_bucket": "bucket",
    }
    if provider == "minio":
        data.update(oss_access_key="ak", oss_secret_key="sk")
    elif provider == "tencent_cos":
        data.update(tencent_cos_secret_id="id", tencent_cos_secret_key="key", tencent_cos_region="r")
    elif provider == "aliyun_oss":
        data.update(
            aliyun_oss_access_key_id="id",
            aliyun_oss_access_key_secret="secret",
            aliyun_oss_endpoint="https://oss.example.com",
        )
    return Settings(**data)


def test_each_provider_builds_expected_storage(monkeypatch):
    for provider in ("minio", "tencent_cos", "aliyun_oss"):
        called = {}

        def _make(bucket, uow, settings=None, provider=provider):
            called["provider"] = provider
            called["bucket"] = bucket
            return provider

        monkeypatch.setattr(factory, "get_settings", lambda p=provider: _settings(p))
        if provider == "minio":
            monkeypatch.setattr(factory, "MinioFileStorage", _make)
        elif provider == "tencent_cos":
            monkeypatch.setattr(factory, "TencentCosFileStorage", _make)
        else:
            monkeypatch.setattr(factory, "AliyunOssFileStorage", _make)

        factory.get_file_storage.cache_clear()
        assert factory.get_file_storage() == provider
        assert called["bucket"] == "bucket"


def test_unknown_provider_raises(monkeypatch):
    monkeypatch.setattr(
        factory, "get_settings",
        lambda: SimpleNamespace(oss_bucket="bucket", oss_provider="unknown"),
    )
    with pytest.raises(ValueError, match="不受支持"):
        factory.get_file_storage()
