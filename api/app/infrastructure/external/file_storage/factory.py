#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""对象存储适配器工厂。

按 OSS_PROVIDER 构造进程级单例; 未知 provider 明确报错, 不静默降级。
"""
import logging
from functools import lru_cache

from app.core.config import get_settings
from app.domain.ports.storage.file_storage import FileStorage
from app.infrastructure.external.file_storage.aliyun_oss_file_storage import AliyunOssFileStorage
from app.infrastructure.external.file_storage.minio_file_storage import MinioFileStorage
from app.infrastructure.external.file_storage.tencent_cos_file_storage import TencentCosFileStorage
from app.infrastructure.storage.postgres import get_uow

logger = logging.getLogger(__name__)


@lru_cache()
def get_file_storage() -> FileStorage:
    """获取对象存储适配器单例

    Returns:
        按 OSS_PROVIDER 构造的 FileStorage 实现

    Raises:
        ValueError: 桶未配置或 provider 不受支持
    """
    settings = get_settings()
    bucket = (settings.oss_bucket or "").strip()
    if not bucket:
        raise ValueError("OSS_BUCKET 未配置")

    provider = settings.oss_provider
    if provider == "minio":
        storage: FileStorage = MinioFileStorage(bucket, get_uow, settings=settings)
    elif provider == "tencent_cos":
        storage = TencentCosFileStorage(bucket, get_uow, settings=settings)
    elif provider == "aliyun_oss":
        storage = AliyunOssFileStorage(bucket, get_uow, settings=settings)
    else:
        raise ValueError(f"不受支持的 OSS_PROVIDER: {provider}")

    logger.info(f"Object storage adapter initialized: provider={provider}, bucket={bucket}")
    return storage
