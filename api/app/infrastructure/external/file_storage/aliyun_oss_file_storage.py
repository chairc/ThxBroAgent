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

"""阿里云 OSS 对象存储适配器。"""
import logging
from typing import Optional

import oss2

from app.infrastructure.external.file_storage.base import (
    BaseObjectFileStorage,
    build_content_disposition,
)

logger = logging.getLogger(__name__)


class AliyunOssFileStorage(BaseObjectFileStorage):
    """基于阿里云 OSS 的对象存储实现"""

    def __init__(
            self,
            bucket: str,
            uow_factory,
            settings=None,
            bucket_client: Optional[oss2.Bucket] = None,
    ) -> None:
        """构造函数

        Args:
            bucket: 桶名
            uow_factory: 工作单元工厂
            settings: 配置(默认全局单例)
            bucket_client: 可选注入的 oss2 Bucket(测试用)
        """
        super().__init__(bucket, uow_factory, settings=settings)
        if bucket_client is not None:
            self._bucket = bucket_client
        else:
            auth = oss2.Auth(
                self._settings.aliyun_oss_access_key_id,
                self._settings.aliyun_oss_access_key_secret,
            )
            self._bucket = oss2.Bucket(
                auth,
                self._settings.aliyun_oss_endpoint,
                self.bucket,
            )

    def _put_object(
            self,
            key: str,
            data: bytes,
            content_type: str,
            metadata: dict[str, str],
    ) -> None:
        self._bucket.put_object(key, data, headers={"Content-Type": content_type})

    def _get_object(self, key: str) -> bytes:
        return self._bucket.get_object(key).read()

    def _presign_get(self, key: str, filename: str) -> str:
        return self._bucket.sign_url(
            "GET",
            key,
            self.presign_expires_seconds,
            params={"response-content-disposition": build_content_disposition(filename)},
            slash_safe=True,
        )

    def _delete_object(self, key: str) -> None:
        self._bucket.delete_object(key)
