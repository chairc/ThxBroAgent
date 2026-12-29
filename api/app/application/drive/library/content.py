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

"""文件库内容与下载 Mixin。

承载文本正文读写（乐观锁/快照清理）、附件快照复用、文件下载与预签名直链。
"""
from __future__ import annotations

import hashlib
from datetime import datetime
from typing import BinaryIO, Optional, Tuple

from app.application.drive.library.normalization import (
    MAX_CONTENT_CHARS,
    MAX_INDEX_CHARS,
    normalize_utc,
)
from app.application.errors.exceptions import (
    BadRequestError,
    ConflictError,
    PayloadTooLargeError,
)
from app.core.i18n import localized
from app.domain.drive.models.drive import (
    CONTENT_KIND_BINARY,
    INDEX_STATUS_READY,
    PERMISSION_EDITOR,
    PERMISSION_VIEWER,
    DriveContent,
    DriveEntry,
)
from app.domain.files.models.file import File
from app.domain.knowledge.text.cjk_tokenizer import join_tokens, tokenize


class DriveContentMixin:
    """文件库文本正文与下载"""

    async def get_text_content(
            self, user_id: str, entry_id: str,
    ) -> Tuple[DriveEntry, DriveContent]:
        """读取文本节点正文

        Args:
            user_id: 当前用户
            entry_id: 节点 ID
        """
        async with self._uow_factory() as uow:
            entry = await self._require_entry_permission(
                uow, user_id, entry_id, PERMISSION_VIEWER,
            )
            content = await uow.drive.get_content(entry.id)
            return entry, content or DriveContent(
                entry_id=entry.id, updated_at=entry.updated_at,
            )

    async def save_text_content(
            self,
            user_id: str,
            entry_id: str,
            content: str,
            base_updated_at: datetime,
    ) -> DriveEntry:
        """保存文本正文(乐观锁)

        Args:
            user_id: 当前用户
            entry_id: 节点 ID
            content: 新正文
            base_updated_at: 客户端基于的版本时间

        Raises:
            ConflictError: 版本不一致
            BadRequestError: 非文本节点
        """
        data = content.encode("utf-8")
        if len(data) > MAX_CONTENT_CHARS:
            raise PayloadTooLargeError(
                localized(
                    "The content exceeds the {max_chars} character limit",
                    max_chars=MAX_CONTENT_CHARS,
                )
            )

        snapshot: Optional[File] = None
        async with self._uow_factory() as uow:
            entry = await self._require_entry_permission(
                uow, user_id, entry_id, PERMISSION_EDITOR,
            )
            if entry.is_folder:
                raise BadRequestError(localized("Folders cannot be edited"))
            if entry.content_kind == CONTENT_KIND_BINARY:
                raise BadRequestError(localized("This entry is not editable"))
            if normalize_utc(base_updated_at) != normalize_utc(entry.updated_at):
                raise ConflictError(
                    localized("The file has been modified, please reload and try again")
                )

            delta_bytes = len(data) - entry.size_bytes
            if delta_bytes > 0:
                await self._ensure_capacity_in_uow(uow, entry.owner_id, delta_bytes)

            old_file_id = entry.file_id
            entry.content_hash = hashlib.sha256(data).hexdigest()
            entry.size_bytes = len(data)
            entry.index_status = INDEX_STATUS_READY
            entry.file_id = None
            entry.updated_at = datetime.now()
            await uow.drive.save_entry(entry)
            await uow.drive.save_content(
                DriveContent(
                    entry_id=entry.id,
                    text_content=content,
                    char_count=len(content),
                ),
                vector_text=join_tokens(tokenize(content[:MAX_INDEX_CHARS])),
            )
            await uow.drive.add_usage(entry.owner_id, delta_bytes)
            if old_file_id:
                snapshot = await uow.file.get_by_id(old_file_id)
                if snapshot is not None:
                    await uow.file.delete(snapshot.id)

        if snapshot is not None:
            await self._delete_object_quietly(snapshot.key, entry_id)
        return entry

    async def ensure_attachment(self, user_id: str, entry_id: str) -> File:
        """确保文本节点存在可加入对话的文件快照

        二进制节点直接返回既有 file；文本节点按当前正文生成快照并按需复用。

        Args:
            user_id: 当前用户
            entry_id: 节点 ID
        """
        async with self._uow_factory() as uow:
            entry = await self._require_entry_permission(
                uow, user_id, entry_id, PERMISSION_VIEWER,
            )
            if entry.file_id:
                file_info = await uow.file.get_by_id(entry.file_id)
                if file_info is not None:
                    return file_info
            if entry.content_kind == CONTENT_KIND_BINARY:
                raise BadRequestError(localized("This entry has no downloadable file"))
            return await self._create_text_snapshot(uow, entry)

    async def download_file(
            self, user_id: str, entry_id: str,
    ) -> Tuple[BinaryIO, File]:
        """下载文件库中的文件

        Args:
            user_id: 当前用户
            entry_id: 节点 ID

        Returns:
            (文件流, 文件元数据)
        """
        async with self._uow_factory() as uow:
            entry = await self._require_entry_permission(
                uow, user_id, entry_id, PERMISSION_VIEWER,
            )
            file_id = await self._resolve_file_id(uow, entry)
        if not file_id:
            raise BadRequestError(localized("This entry has no downloadable file"))
        return await self._file_storage.download_file(file_id)

    async def get_download_url(self, user_id: str, entry_id: str) -> str:
        """获取文件库文件的预签名直链

        Args:
            user_id: 当前用户
            entry_id: 节点 ID
        """
        async with self._uow_factory() as uow:
            entry = await self._require_entry_permission(
                uow, user_id, entry_id, PERMISSION_VIEWER,
            )
            file_id = await self._resolve_file_id(uow, entry)
        if not file_id:
            raise BadRequestError(localized("This entry has no downloadable file"))
        return await self._file_storage.get_download_url(file_id)
