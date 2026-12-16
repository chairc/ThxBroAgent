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

"""对象存储 provider 配置与生产校验单元测试。"""
import pytest

from app.core.config import Settings


def _prod(**overrides) -> dict:
    data = {
        "env": "production",
        "secret_key": "a" * 64,
        "cors_allowed_origins": "https://app.example.com",
        "oss_access_key": "prod-ak",
        "oss_secret_key": "prod-sk",
        "oss_public_endpoint": "https://minio.example.com",
    }
    data.update(overrides)
    return data


def test_minio_production_config_is_valid():
    settings = Settings(**_prod())
    assert settings.oss_provider == "minio"
    assert settings.oss_bucket == "thxbro"


def test_minio_missing_credentials_fails_in_production():
    with pytest.raises(ValueError, match="OSS_ACCESS_KEY"):
        Settings(**_prod(oss_access_key=""))


def test_minio_default_credentials_rejected_in_production():
    with pytest.raises(ValueError, match="minioadmin"):
        Settings(**_prod(oss_access_key="minioadmin", oss_secret_key="minioadmin"))


def test_minio_missing_public_endpoint_fails_in_production():
    with pytest.raises(ValueError, match="OSS_PUBLIC_ENDPOINT"):
        Settings(**_prod(oss_public_endpoint=""))


def test_tencent_provider_requires_credentials():
    with pytest.raises(ValueError, match="腾讯COS配置不完整"):
        Settings(**_prod(oss_provider="tencent_cos"))

    settings = Settings(**_prod(
        oss_provider="tencent_cos",
        tencent_cos_secret_id="id",
        tencent_cos_secret_key="key",
        tencent_cos_region="ap-guangzhou",
        oss_bucket="bucket-1250000000",
    ))
    assert settings.oss_provider == "tencent_cos"


def test_aliyun_provider_requires_endpoint():
    with pytest.raises(ValueError, match="阿里云OSS配置不完整"):
        Settings(**_prod(oss_provider="aliyun_oss"))

    settings = Settings(**_prod(
        oss_provider="aliyun_oss",
        aliyun_oss_access_key_id="id",
        aliyun_oss_access_key_secret="secret",
        aliyun_oss_endpoint="https://oss-cn-hangzhou.aliyuncs.com",
        oss_bucket="bucket",
    ))
    assert settings.oss_provider == "aliyun_oss"


def test_invalid_provider_is_rejected():
    with pytest.raises(ValueError, match="OSS_PROVIDER"):
        Settings(env="development", oss_provider="unknown")


def test_addressing_style_falls_back():
    settings = Settings(env="development", oss_addressing_style="unknown")
    assert settings.oss_addressing_style == "path"


def test_presign_expiry_must_be_positive_in_production():
    with pytest.raises(ValueError, match="OSS_PRESIGN_EXPIRES_SECONDS"):
        Settings(**_prod(oss_presign_expires_seconds=0))
