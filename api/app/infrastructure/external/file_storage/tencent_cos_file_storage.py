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

"""腾讯云 COS 对象存储适配器。"""
import logging
from io import BytesIO
from typing import Optional

from qcloud_cos import CosConfig, CosS3Client

from app.infrastructure.external.file_storage.base import (
    BaseObjectFileStorage,
    build_content_disposition,
)

logger = logging.getLogger(__name__)


class TencentCosFileStorage(BaseObjectFileStorage):
    """基于腾讯云 COS 的对象存储实现"""

    def __init__(
            self,
            bucket: str,
            uow_factory,
            settings=None,
            client: Optional[CosS3Client] = None,
    ) -> None:
        """构造函数

        Args:
            bucket: 桶名(需带 appid)
            uow_factory: 工作单元工厂
            settings: 配置(默认全局单例)
            client: 可选注入的 COS 客户端(测试用)
        """
        super().__init__(bucket, uow_factory, settings=settings)
        if client is not None:
            self._client = client
        else:
            config = CosConfig(
                Region=self._settings.tencent_cos_region,
                SecretId=self._settings.tencent_cos_secret_id,
                SecretKey=self._settings.tencent_cos_secret_key,
                Scheme=self._settings.tencent_cos_scheme,
                Timeout=self._settings.oss_upload_timeout_seconds,
            )
            self._client = CosS3Client(config)

    def _put_object(
            self,
            key: str,
            data: bytes,
            content_type: str,
            metadata: dict[str, str],
    ) -> None:
        self._client.put_object(
            Bucket=self.bucket,
            Body=BytesIO(data),
            Key=key,
            ContentType=content_type,
        )

    def _get_object(self, key: str) -> bytes:
        response = self._client.get_object(Bucket=self.bucket, Key=key)
        body = response.get("Body")
        if hasattr(body, "get_raw_stream"):
            return body.get_raw_stream().read()
        if hasattr(body, "get_stream"):
            return body.get_stream().read()
        return body.read()

    def _presign_get(self, key: str, filename: str) -> str:
        return self._client.get_presigned_download_url(
            Bucket=self.bucket,
            Key=key,
            Expired=self.presign_expires_seconds,
            Params={"response-content-disposition": build_content_disposition(filename)},
        )

    def _delete_object(self, key: str) -> None:
        self._client.delete_object(Bucket=self.bucket, Key=key)
