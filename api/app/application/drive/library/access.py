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

"""文件库服务内部访问与配额辅助 Mixin。

承载节点加载、有效权限解析、所有者/父目录校验、配额解析与校验、
文本快照生成、对象清理与正文抽取等共享内部辅助。
"""
from __future__ import annotations

import logging
import os.path
from io import BytesIO
from typing import Optional, Tuple

from fastapi import UploadFile

from app.application.errors.exceptions import (
    BadRequestError,
    ForbiddenError,
    NotFoundError,
    QuotaExceededError,
)
from app.core.features import is_library_quota_enforce_enabled
from app.core.i18n import localized
from app.core.system_settings import get_override
from app.domain.drive.models.drive import (
    CONTENT_KIND_BINARY,
    CONTENT_KIND_HTML,
    CONTENT_KIND_MARKDOWN,
    CONTENT_KIND_TEXT,
    INDEX_STATUS_FAILED,
    INDEX_STATUS_READY,
    DriveEntry,
)
from app.domain.drive.services.permissions import (
    has_permission,
    is_owner,
    resolve_permission,
)
from app.domain.files.models.file import File
from app.domain.knowledge.parsing.binary_extractors import (
    extract_text,
    is_binary_extractable,
)
from app.domain.ports.storage.uow import IUnitOfWork

logger = logging.getLogger(__name__)


class DriveAccessMixin:
    """文件库共享内部辅助"""

    async def _resolve_quota(self, uow: IUnitOfWork, user_id: str) -> int:
        """解析用户生效配额：单用户覆盖 > 全局默认 > 不限"""
        quota = await uow.drive.get_quota(user_id)
        if quota is not None:
            return max(int(quota.quota_bytes), 0)
        try:
            return max(int(get_override("library_config.default_quota_bytes", 0) or 0), 0)
        except (TypeError, ValueError):
            return 0

    async def _ensure_capacity_in_uow(
            self, uow: IUnitOfWork, user_id: str, delta_bytes: int,
    ) -> None:
        """在当前工作单元内加锁校验配额"""
        if delta_bytes <= 0 or not is_library_quota_enforce_enabled():
            return
        quota = await self._resolve_quota(uow, user_id)
        if quota <= 0:
            return
        usage = await uow.drive.get_usage_for_update(user_id)
        if usage.used_bytes + delta_bytes > quota:
            raise QuotaExceededError(localized("Storage quota exceeded"))

    async def _resolve_file_id(
            self, uow: IUnitOfWork, entry: DriveEntry,
    ) -> Optional[str]:
        """解析可下载的文件 ID；文本节点按当前正文生成快照"""
        if entry.file_id:
            return entry.file_id
        if entry.content_kind == CONTENT_KIND_BINARY:
            return None
        snapshot = await self._create_text_snapshot(uow, entry)
        return snapshot.id

    async def _create_text_snapshot(self, uow: IUnitOfWork, entry: DriveEntry) -> File:
        """按当前正文生成文件快照并写回 file_id(不改 updated_at)"""
        content = await uow.drive.get_content(entry.id)
        text = content.text_content if content else ""
        data = text.encode("utf-8")
        filename = entry.name
        if not os.path.splitext(filename)[1]:
            filename = f"{filename}{self._default_extension(entry.content_kind)}"
        upload = UploadFile(file=BytesIO(data), filename=filename, size=len(data))
        file_info = await self._file_storage.upload_file(upload)
        await uow.drive.set_export_file_id(entry.id, file_info.id)
        return file_info

    @staticmethod
    def _default_extension(content_kind: str) -> str:
        """按正文类型返回默认扩展名"""
        if content_kind == CONTENT_KIND_MARKDOWN:
            return ".md"
        if content_kind == CONTENT_KIND_HTML:
            return ".html"
        return ".txt"

    async def _delete_object_quietly(self, key: str, entry_id: str) -> None:
        """删除旧快照对象，失败只记录日志"""
        if not key:
            return
        try:
            await self._file_storage.delete_object(key)
        except Exception as e:
            logger.warning(
                f"Drive snapshot delete failed, cleanup later: entry={entry_id}, key={key}, error={e}"
            )

    @staticmethod
    def _extract_content(
            filename: str, raw: bytes, content_kind: str,
    ) -> Tuple[str, str]:
        """抽取可检索文本

        Args:
            filename: 文件名
            raw: 原始字节
            content_kind: 正文类型

        Returns:
            (文本内容, 索引状态)；抽取失败时返回空文本与 failed
        """
        if content_kind in {
            CONTENT_KIND_MARKDOWN,
            CONTENT_KIND_HTML,
            CONTENT_KIND_TEXT,
        }:
            return raw.decode("utf-8", errors="replace").lstrip("\ufeff"), INDEX_STATUS_READY

        if is_binary_extractable(filename):
            try:
                text = extract_text(filename, raw)
            except ValueError as e:
                logger.warning(f"Drive text extraction failed: file={filename}, error={e}")
                return "", INDEX_STATUS_FAILED
            return text, INDEX_STATUS_READY if text.strip() else INDEX_STATUS_FAILED

        # 图片/压缩包等无文本格式：不阻断上传，名称仍可搜索
        return "", INDEX_STATUS_READY

    async def _require_entry_permission(
            self,
            uow: IUnitOfWork,
            user_id: str,
            entry_id: str,
            required: str,
    ) -> DriveEntry:
        """要求当前用户对节点具备指定权限(无权限按不存在处理)"""
        entry = await self._load_entry(uow, entry_id)
        permission = await self._resolve_permission(uow, user_id, entry)
        if not has_permission(permission, required):
            raise NotFoundError(
                localized("The drive entry [{entry_id}] does not exist", entry_id=entry_id)
            )
        return entry

    async def _load_entry(self, uow: IUnitOfWork, entry_id: str) -> DriveEntry:
        """读取节点，不存在时抛 404"""
        entry = await uow.drive.get_entry(entry_id)
        if entry is None:
            raise NotFoundError(
                localized("The drive entry [{entry_id}] does not exist", entry_id=entry_id)
            )
        return entry

    async def _resolve_permission(
            self, uow: IUnitOfWork, user_id: str, entry: DriveEntry,
    ) -> Optional[str]:
        """解析当前用户对节点的有效权限"""
        direct = await uow.drive.get_share(entry.id, user_id)
        inherited = await uow.drive.get_inherited_permission(entry.id, user_id)
        return resolve_permission(
            entry.owner_id,
            user_id,
            direct.permission if direct else None,
            inherited,
        )

    async def _require_owner(
            self, uow: IUnitOfWork, user_id: str, entry_id: str,
    ) -> DriveEntry:
        """要求当前用户是节点所有者"""
        entry = await self._load_entry(uow, entry_id)
        permission = await self._resolve_permission(uow, user_id, entry)
        if not is_owner(permission):
            raise ForbiddenError(localized("You do not have permission to modify this entry"))
        return entry

    async def _require_parent(
            self, uow: IUnitOfWork, user_id: str, parent_id: Optional[str],
    ) -> Optional[DriveEntry]:
        """校验父目录存在、为文件夹且属于当前用户"""
        if parent_id is None:
            return None
        parent = await uow.drive.get_entry(parent_id)
        if parent is None:
            raise NotFoundError(localized("The parent folder does not exist"))
        if not parent.is_folder:
            raise BadRequestError(localized("The parent entry must be a folder"))
        if parent.owner_id != user_id:
            raise ForbiddenError(localized("You do not have permission to modify this entry"))
        return parent
