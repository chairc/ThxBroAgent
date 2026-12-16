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

"""对象存储适配层公共实现。

负责对象键生成、DB 记录校验、上传落库与下载包装；具体后端只需实现
put/get/presign 三个原子操作。所有同步 SDK 调用通过 asyncio.to_thread 执行。
"""
import asyncio
import logging
import os.path
import urllib.parse
import uuid
from datetime import datetime, timezone
from io import BytesIO
from typing import BinaryIO, Callable, Tuple

from fastapi import UploadFile

from app.domain.errors import NotFoundError, ServerRequestsError, ValidationError
from app.core.config import get_settings
from app.domain.files.models.file import File
from app.domain.files.utils.filename_utils import FilenameUtils, OSSExtensionMapper
from app.domain.ports.storage.file_storage import FileStorage
from app.domain.ports.storage.uow import IUnitOfWork

logger = logging.getLogger(__name__)


def is_browser_url(value: str) -> bool:
    """判断值是否为浏览器可直接访问的 http(s) 地址

    Args:
        value: 待判断字符串

    Returns:
        bool: http(s) 前缀且为纯 ASCII 时返回 True
    """
    return value.startswith(("http://", "https://")) and value.isascii()


def build_content_disposition(filename: str) -> str:
    """构造下载响应头 Content-Disposition

    Args:
        filename: 原始文件名

    Returns:
        形如 attachment; filename*=UTF-8''xxx 的响应头值
    """
    return f"attachment; filename*=UTF-8''{urllib.parse.quote(filename or 'download')}"


class BaseObjectFileStorage(FileStorage):
    """对象存储公共实现(模板方法)"""

    def __init__(
            self,
            bucket: str,
            uow_factory: Callable[[], IUnitOfWork],
            settings=None,
    ) -> None:
        """构造函数

        Args:
            bucket: 桶名
            uow_factory: 工作单元工厂
            settings: 配置(默认取全局单例,测试可注入)
        """
        if not bucket.strip():
            raise ValueError("OSS_BUCKET 未配置")
        self.bucket = bucket
        self._settings = settings or get_settings()
        self._uow_factory = uow_factory
        self._ready = False
        self._ready_lock = asyncio.Lock()

    # ==================== FileStorage 协议 ====================

    async def upload_file(self, upload_file: UploadFile, file_id: str = "") -> File:
        """上传文件到对象存储并落库

        Args:
            upload_file: FastAPI 上传文件对象
            file_id: 指定文件 id(非空则复用,供异步同步链路保持登记 id 一致)

        Returns:
            File: 文件元数据(key 为对象键)

        Raises:
            RuntimeError: 对象存储上传失败
        """
        await self._ensure_ready()
        file_id = file_id or str(uuid.uuid4())
        original_filename = FilenameUtils.normalize_filename(upload_file.filename or "unnamed")
        _, file_extension = os.path.splitext(original_filename)
        oss_ext = OSSExtensionMapper.map_extension(file_extension) if file_extension else ""

        await upload_file.seek(0)
        content = await upload_file.read()
        content_type = upload_file.content_type or "application/octet-stream"
        object_key = self._build_object_key(file_id, oss_ext)

        try:
            await asyncio.to_thread(
                self._put_object,
                object_key,
                content,
                content_type,
                {"original-filename": urllib.parse.quote(original_filename)},
            )
        except Exception as e:
            logger.error(f"Object storage upload failed: file={original_filename}, key={object_key}, error={e}")
            raise RuntimeError(f"对象存储上传失败: {e}")

        logger.info(
            f"File uploaded successfully: {original_filename} (object key: {object_key}, ID: {file_id})"
        )
        file = File(
            id=file_id,
            filename=original_filename,
            key=object_key,
            extension=file_extension.lstrip("."),
            mime_type=content_type,
            size=len(content),
        )
        # UoW并发安全: 每次创建独立实例,避免并发上传时 db_session 相互覆盖
        async with self._uow_factory() as uow:
            await uow.file.save(file)
        return file

    async def download_file(self, file_id: str) -> Tuple[BinaryIO, File]:
        """按文件 id 下载对象

        Args:
            file_id: 文件 ID

        Returns:
            (文件流, 文件元数据)

        Raises:
            NotFoundError: DB 无记录
            ValidationError: 未同步完成
            ServerRequestsError: 对象存储下载失败
        """
        file = await self._get_downloadable_file(file_id)
        try:
            data = await asyncio.to_thread(self._get_object, file.key)
        except Exception as e:
            logger.error(f"Object storage download failed: file_id={file_id}, key={file.key}, error={e}")
            raise ServerRequestsError("对象存储下载文件失败,请稍后重试")
        return BytesIO(data), file

    async def get_download_url(self, file_id: str) -> str:
        """生成浏览器可访问的预签名下载地址

        Args:
            file_id: 文件 ID

        Returns:
            预签名 URL;历史 http(s) 值原样返回

        Raises:
            NotFoundError/ValidationError: 文件不存在或未同步
        """
        file = await self._get_downloadable_file(file_id)
        # 防御性兼容: 历史数据可能仍是完整直链
        if is_browser_url(file.key):
            return file.key
        try:
            return await asyncio.to_thread(self._presign_get, file.key, file.filename)
        except Exception as e:
            logger.error(f"Object storage presign failed: file_id={file_id}, key={file.key}, error={e}")
            raise ServerRequestsError("对象存储生成下载地址失败,请稍后重试")

    async def health_check(self) -> str:
        """上传探针对象并生成预签名地址(部署冒烟用,不写 files 表)

        Returns:
            探针对象键

        Raises:
            RuntimeError: 桶不可用或上传失败
        """
        await self._ensure_ready()
        key = self._build_object_key(f"deploy-smoke-{uuid.uuid4().hex}", ".txt")
        await asyncio.to_thread(
            self._put_object,
            key,
            b"deploy-smoke",
            "text/plain",
            {},
        )
        await asyncio.to_thread(self._presign_get, key, "deploy-smoke.txt")
        return key

    async def delete_object(self, key: str) -> None:
        """删除对象存储中的对象（幂等）

        Args:
            key: 对象键

        Raises:
            RuntimeError: 对象存储删除失败
        """
        if not key or is_browser_url(key):
            return
        await self._ensure_ready()
        try:
            await asyncio.to_thread(self._delete_object, key)
        except Exception as e:
            logger.error(f"Object storage delete failed: key={key}, error={e}")
            raise RuntimeError(f"对象存储删除失败: {e}")

    # ==================== 公共校验与键生成 ====================

    async def _get_downloadable_file(self, file_id: str) -> File:
        """下载/预签名前置校验

        Args:
            file_id: 文件 ID

        Returns:
            可下载的 File 记录

        Raises:
            NotFoundError: DB 无记录
            ValidationError: 同步中/同步失败/对象键为空
        """
        async with self._uow_factory() as uow:
            file = await uow.file.get_by_id(file_id)
        if not file:
            raise NotFoundError(f"该文件[{file_id}]不存在")

        sync_status = getattr(file, "sync_status", "SYNCED")
        if sync_status == "PENDING":
            raise ValidationError(f"文件[{file.filename or file_id}]正在同步到对象存储,请稍后重试下载")
        if sync_status == "FAILED":
            raise ValidationError(f"文件[{file.filename or file_id}]同步对象存储失败,请联系管理员")
        if not file.key:
            raise ValidationError(f"文件[{file.filename or file_id}]未同步到对象存储,无法下载")
        return file

    def _build_object_key(self, file_id: str, extension: str) -> str:
        """生成对象键 `{prefix}/{yyyy}/{mm}/{dd}/{file_id}{ext}`

        Args:
            file_id: 文件 ID
            extension: 已映射扩展名(含点)

        Returns:
            对象键
        """
        prefix = (self._settings.oss_key_prefix or "").strip().strip("/")
        now = datetime.now(timezone.utc)
        parts = [prefix] if prefix else []
        parts.extend([f"{now.year:04d}", f"{now.month:02d}", f"{now.day:02d}"])
        name = f"{file_id}{extension}"
        return "/".join([*parts, name])

    async def _ensure_ready(self) -> None:
        """惰性执行后端初始化(如 MinIO 建桶),只执行一次"""
        if self._ready:
            return
        async with self._ready_lock:
            if self._ready:
                return
            await asyncio.to_thread(self.ensure_bucket)
            self._ready = True

    # ==================== 后端原子操作 ====================

    def ensure_bucket(self) -> None:
        """确保桶可用(默认无操作,MinIO 覆盖)"""
        return None

    def _put_object(
            self,
            key: str,
            data: bytes,
            content_type: str,
            metadata: dict[str, str],
    ) -> None:
        """上传对象(由具体后端实现)

        Args:
            key: 对象键
            data: 文件字节
            content_type: MIME 类型
            metadata: 对象元数据
        """
        raise NotImplementedError

    def _get_object(self, key: str) -> bytes:
        """读取对象字节(由具体后端实现)

        Args:
            key: 对象键
        """
        raise NotImplementedError

    def _presign_get(self, key: str, filename: str) -> str:
        """生成 GET 预签名 URL(由具体后端实现)

        Args:
            key: 对象键
            filename: 原始文件名(用于 Content-Disposition)
        """
        raise NotImplementedError

    def _delete_object(self, key: str) -> None:
        """删除对象(由具体后端实现)

        Args:
            key: 对象键
        """
        raise NotImplementedError

    # ==================== 工具 ====================

    @property
    def presign_expires_seconds(self) -> int:
        """预签名有效期(秒)"""
        return self._settings.oss_presign_expires_seconds
