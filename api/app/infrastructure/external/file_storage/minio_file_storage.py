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

"""MinIO(S3 协议)对象存储适配器。

使用 boto3 访问 MinIO; 服务端内部端点负责 put/get, 公开端点仅用于生成
浏览器可访问的预签名 URL。
"""
import logging

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.infrastructure.external.file_storage.base import (
    BaseObjectFileStorage,
    build_content_disposition,
)

logger = logging.getLogger(__name__)


class MinioFileStorage(BaseObjectFileStorage):
    """基于 MinIO(S3) 的对象存储实现"""

    def __init__(
            self,
            bucket: str,
            uow_factory,
            settings=None,
            client=None,
            presign_client=None,
    ) -> None:
        """构造函数

        Args:
            bucket: 桶名
            uow_factory: 工作单元工厂
            settings: 配置(默认全局单例)
            client: 可选注入的内部端点客户端(测试用)
            presign_client: 可选注入的公开端点客户端(测试用)
        """
        super().__init__(bucket, uow_factory, settings=settings)
        endpoint = self._normalize_endpoint(self._settings.oss_endpoint)
        public_endpoint = self._normalize_endpoint(
            self._settings.oss_public_endpoint or self._settings.oss_endpoint
        )
        self._client = client or self._build_client(endpoint)
        self._presign_client = (
            presign_client
            or (self._client if public_endpoint == endpoint else self._build_client(public_endpoint))
        )

    def _build_client(self, endpoint: str):
        """构建 boto3 S3 客户端

        Args:
            endpoint: S3 兼容端点

        Returns:
            boto3 客户端
        """
        timeout = self._settings.oss_upload_timeout_seconds
        config = Config(
            signature_version="s3v4",
            s3={"addressing_style": self._settings.oss_addressing_style},
            connect_timeout=timeout,
            read_timeout=timeout,
            retries={"max_attempts": 1, "mode": "standard"},
        )
        return boto3.client(
            "s3",
            endpoint_url=endpoint,
            aws_access_key_id=self._settings.oss_access_key,
            aws_secret_access_key=self._settings.oss_secret_key,
            region_name=self._settings.oss_region,
            config=config,
        )

    def _normalize_endpoint(self, endpoint: str) -> str:
        """补全端点协议头

        Args:
            endpoint: 配置端点

        Returns:
            带 http/https 的端点
        """
        value = (endpoint or "").strip().rstrip("/")
        if value.startswith(("http://", "https://")):
            return value
        scheme = "https" if self._settings.oss_secure else "http"
        return f"{scheme}://{value}"

    def ensure_bucket(self) -> None:
        """确保 MinIO 桶存在(按配置决定是否自动创建)

        Raises:
            RuntimeError: 桶不存在且未开启自动创建,或创建失败
        """
        try:
            self._client.head_bucket(Bucket=self.bucket)
            return
        except (ClientError, BotoCoreError) as e:
            code = _client_error_code(e)
            if code not in {"404", "NoSuchBucket", "NotFound"}:
                raise RuntimeError(f"对象存储桶不可用: {self.bucket}, {e}")

        if not self._settings.oss_auto_create_bucket:
            raise RuntimeError(f"对象存储桶不存在且未开启自动创建: {self.bucket}")

        kwargs = {"Bucket": self.bucket}
        if self._settings.oss_region and self._settings.oss_region != "us-east-1":
            kwargs["CreateBucketConfiguration"] = {
                "LocationConstraint": self._settings.oss_region,
            }
        try:
            self._client.create_bucket(**kwargs)
            logger.info(f"MinIO bucket created successfully: {self.bucket}")
        except (ClientError, BotoCoreError) as e:
            code = _client_error_code(e)
            if code in {"BucketAlreadyOwnedByYou", "BucketAlreadyExists"}:
                return
            raise RuntimeError(f"对象存储桶创建失败: {self.bucket}, {e}")

    def _put_object(
            self,
            key: str,
            data: bytes,
            content_type: str,
            metadata: dict[str, str],
    ) -> None:
        self._client.put_object(
            Bucket=self.bucket,
            Key=key,
            Body=data,
            ContentType=content_type,
            Metadata=metadata,
        )

    def _get_object(self, key: str) -> bytes:
        response = self._client.get_object(Bucket=self.bucket, Key=key)
        return response["Body"].read()

    def _presign_get(self, key: str, filename: str) -> str:
        return self._presign_client.generate_presigned_url(
            "get_object",
            Params={
                "Bucket": self.bucket,
                "Key": key,
                "ResponseContentDisposition": build_content_disposition(filename),
            },
            ExpiresIn=self.presign_expires_seconds,
        )

    def _delete_object(self, key: str) -> None:
        self._client.delete_object(Bucket=self.bucket, Key=key)


def _client_error_code(error: Exception) -> str:
    """提取 boto3 ClientError 错误码

    Args:
        error: 异常

    Returns:
        错误码字符串;非 ClientError 返回空串
    """
    if not isinstance(error, ClientError):
        return ""
    return str(error.response.get("Error", {}).get("Code") or "")
