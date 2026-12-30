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

"""文件库节点管理 Mixin。

承载列表/检索/详情、上传、新建文本文件与目录、重命名/移动、级联删除
与收藏，保持原归属校验、配额、去重与清理语义。
"""
from __future__ import annotations

import hashlib
import logging
import os.path
from datetime import datetime
from typing import List, Optional

from fastapi import UploadFile

from app.application.drive.library.normalization import (
    MAX_CONTENT_CHARS,
    MAX_INDEX_CHARS,
    MAX_SEARCH_LIMIT,
    TEXT_FORMAT_CONFIG,
    normalize_entry_name,
    resolve_content_kind,
)
from app.application.errors.exceptions import (
    BadRequestError,
    ConflictError,
    NotFoundError,
    PayloadTooLargeError,
)
from app.core.config import get_settings
from app.core.i18n import localized
from app.domain.drive.models.drive import (
    CONTENT_KIND_BINARY,
    ENTRY_TYPE_FILE,
    ENTRY_TYPE_FOLDER,
    INDEX_STATUS_READY,
    PERMISSION_VIEWER,
    DriveContent,
    DriveEntry,
)
from app.domain.files.utils.filename_utils import FilenameUtils
from app.domain.knowledge.text.cjk_tokenizer import join_tokens, tokenize

logger = logging.getLogger(__name__)


class DriveEntriesMixin:
    """文件库节点 CRUD 与列表"""

    async def list_entries(
            self,
            user_id: str,
            parent_id: Optional[str] = None,
            entry_filter: str = "all",
    ) -> List[DriveEntry]:
        """列出当前用户可见的节点

        Args:
            user_id: 当前用户
            parent_id: 父目录 ID(null=根目录)
            entry_filter: all / favorite / shared
        """
        async with self._uow_factory() as uow:
            if entry_filter == "favorite":
                return await uow.drive.list_favorite_entries(user_id)
            if entry_filter == "shared":
                return await uow.drive.list_shared_entries(user_id)
            return await uow.drive.list_entries(user_id, parent_id)

    async def search_entries(
            self, user_id: str, query: str, limit: int = 50,
    ) -> List[DriveEntry]:
        """检索当前用户可见的节点名称与正文

        Args:
            user_id: 当前用户
            query: 检索词
            limit: 返回上限
        """
        keyword = (query or "").strip()
        if not keyword:
            return []
        tokens = join_tokens(tokenize(keyword)[:64], separator=" | ")
        safe_limit = max(1, min(limit, MAX_SEARCH_LIMIT))
        async with self._uow_factory() as uow:
            return await uow.drive.search_entries(
                user_id=user_id,
                query_text=keyword,
                query_tokens=tokens,
                limit=safe_limit,
            )

    async def get_entry(self, user_id: str, entry_id: str) -> DriveEntry:
        """读取节点详情(无权限时按不存在处理)

        Args:
            user_id: 当前用户
            entry_id: 节点 ID
        """
        async with self._uow_factory() as uow:
            entry = await self._load_entry(uow, entry_id)
            permission = await self._resolve_permission(uow, user_id, entry)
            if permission is None:
                raise NotFoundError(
                    localized("The drive entry [{entry_id}] does not exist", entry_id=entry_id)
                )
            return entry

    async def upload_file(
            self,
            user_id: str,
            upload_file: UploadFile,
            parent_id: Optional[str] = None,
    ) -> DriveEntry:
        """上传文件到文件库

        复用对象存储适配器写入 files 表，再登记 drive_entries；
        文本类文件与可抽取的 PDF/Office 文件同步建立全文检索内容。

        Args:
            user_id: 当前用户
            upload_file: FastAPI 上传文件对象
            parent_id: 父目录 ID(null=根目录)

        Raises:
            PayloadTooLargeError: 文件超过单文件上限
            ConflictError: 同级存在同名条目
        """
        filename = FilenameUtils.normalize_filename(upload_file.filename or "unnamed")
        normalized = normalize_entry_name(filename)
        max_bytes = get_settings().library_max_file_bytes

        await upload_file.seek(0)
        raw = await upload_file.read()
        if len(raw) > max_bytes:
            raise PayloadTooLargeError(
                localized(
                    "The file exceeds the {max_mb} MB limit",
                    max_mb=max_bytes // 1024 // 1024,
                )
            )
        await upload_file.seek(0)

        async with self._uow_factory() as uow:
            await self._require_parent(uow, user_id, parent_id)
            duplicate = await uow.drive.find_child_by_name(user_id, parent_id, normalized)
            if duplicate is not None:
                raise ConflictError(
                    localized("An entry named [{name}] already exists in this folder", name=normalized)
                )
            await self._ensure_capacity_in_uow(uow, user_id, len(raw))

            file_info = await self._file_storage.upload_file(upload_file)
            content_kind = resolve_content_kind(filename)
            text_content, index_status = self._extract_content(filename, raw, content_kind)
            entry = DriveEntry(
                owner_id=user_id,
                parent_id=parent_id,
                entry_type=ENTRY_TYPE_FILE,
                name=normalized,
                extension=os.path.splitext(filename)[1].lstrip(".").lower(),
                mime_type=file_info.mime_type,
                size_bytes=file_info.size,
                file_id=file_info.id,
                content_kind=content_kind,
                content_hash=hashlib.sha256(raw).hexdigest(),
                index_status=index_status,
            )
            await uow.drive.save_entry(entry)
            await uow.drive.save_content(
                DriveContent(
                    entry_id=entry.id,
                    text_content=text_content,
                    char_count=len(text_content),
                ),
                vector_text=join_tokens(tokenize(text_content[:MAX_INDEX_CHARS])),
            )
            await uow.drive.add_usage(user_id, len(raw))
            return entry

    async def create_text_file(
            self,
            user_id: str,
            name: str,
            file_format: str,
            parent_id: Optional[str] = None,
            content: str = "",
    ) -> DriveEntry:
        """新建文本文件(Markdown/HTML/TXT)

        Args:
            user_id: 当前用户
            name: 文件名(无扩展名时按格式补全)
            file_format: markdown / html / text
            parent_id: 父目录 ID(null=根目录)
            content: 初始正文

        Raises:
            BadRequestError: 格式不支持
            PayloadTooLargeError: 正文超过上限
            ConflictError: 同级存在同名条目
        """
        config = TEXT_FORMAT_CONFIG.get(file_format)
        if config is None:
            raise BadRequestError(
                localized("Unsupported file format: {file_format}", file_format=file_format)
            )
        content_kind, default_extension = config
        filename = (name or "").strip()
        if not filename:
            raise BadRequestError(localized("Entry name cannot be empty"))
        if not os.path.splitext(filename)[1]:
            filename = f"{filename}{default_extension}"
        filename = normalize_entry_name(filename)

        data = content.encode("utf-8")
        if len(data) > MAX_CONTENT_CHARS:
            raise PayloadTooLargeError(
                localized(
                    "The content exceeds the {max_chars} character limit",
                    max_chars=MAX_CONTENT_CHARS,
                )
            )

        async with self._uow_factory() as uow:
            await self._require_parent(uow, user_id, parent_id)
            duplicate = await uow.drive.find_child_by_name(user_id, parent_id, filename)
            if duplicate is not None:
                raise ConflictError(
                    localized("An entry named [{name}] already exists in this folder", name=filename)
                )
            await self._ensure_capacity_in_uow(uow, user_id, len(data))
            entry = DriveEntry(
                owner_id=user_id,
                parent_id=parent_id,
                entry_type=ENTRY_TYPE_FILE,
                name=filename,
                extension=os.path.splitext(filename)[1].lstrip(".").lower(),
                mime_type="",
                size_bytes=len(data),
                content_kind=content_kind,
                content_hash=hashlib.sha256(data).hexdigest(),
                index_status=INDEX_STATUS_READY,
            )
            await uow.drive.save_entry(entry)
            await uow.drive.save_content(
                DriveContent(
                    entry_id=entry.id,
                    text_content=content,
                    char_count=len(content),
                ),
                vector_text=join_tokens(tokenize(content[:MAX_INDEX_CHARS])),
            )
            await uow.drive.add_usage(user_id, len(data))
            return entry

    async def create_folder(
            self, user_id: str, name: str, parent_id: Optional[str] = None,
    ) -> DriveEntry:
        """创建文件夹

        Args:
            user_id: 当前用户
            name: 文件夹名称
            parent_id: 父目录 ID(null=根目录)
        """
        normalized = normalize_entry_name(name)
        async with self._uow_factory() as uow:
            await self._require_parent(uow, user_id, parent_id)
            duplicate = await uow.drive.find_child_by_name(user_id, parent_id, normalized)
            if duplicate is not None:
                raise ConflictError(
                    localized("An entry named [{name}] already exists in this folder", name=normalized)
                )
            folder = DriveEntry(
                owner_id=user_id,
                parent_id=parent_id,
                entry_type=ENTRY_TYPE_FOLDER,
                name=normalized,
                content_kind=CONTENT_KIND_BINARY,
            )
            await uow.drive.save_entry(folder)
            return folder

    async def update_entry(
            self,
            user_id: str,
            entry_id: str,
            name: Optional[str] = None,
            parent_id: Optional[str] = None,
            move_parent: bool = False,
    ) -> DriveEntry:
        """重命名或移动节点

        Args:
            user_id: 当前用户
            entry_id: 节点 ID
            name: 新名称(为空表示不修改)
            parent_id: 新父目录(null=根目录)
            move_parent: 是否应用 parent_id(区分“未传”与“移到根目录”)
        """
        async with self._uow_factory() as uow:
            entry = await self._require_owner(uow, user_id, entry_id)
            new_name = normalize_entry_name(name) if name is not None else entry.name
            target_parent_id = entry.parent_id

            if move_parent:
                if parent_id == entry.id:
                    raise BadRequestError(
                        localized("Cannot move a folder into itself or its descendants")
                    )
                if parent_id is not None:
                    await self._require_parent(uow, user_id, parent_id)
                    if entry.is_folder:
                        descendants = await uow.drive.list_descendant_ids(entry.id)
                        if parent_id in descendants:
                            raise BadRequestError(
                                localized("Cannot move a folder into itself or its descendants")
                            )
                target_parent_id = parent_id

            if new_name != entry.name or target_parent_id != entry.parent_id:
                duplicate = await uow.drive.find_child_by_name(
                    user_id, target_parent_id, new_name, exclude_id=entry.id,
                )
                if duplicate is not None:
                    raise ConflictError(
                        localized(
                            "An entry named [{name}] already exists in this folder",
                            name=new_name,
                        )
                    )

            entry.name = new_name
            entry.parent_id = target_parent_id
            entry.updated_at = datetime.now()
            await uow.drive.save_entry(entry)
            return entry

    async def delete_entry(self, user_id: str, entry_id: str) -> None:
        """删除节点(文件夹级联删除子树与关联文件对象)

        Args:
            user_id: 当前用户
            entry_id: 节点 ID
        """
        async with self._uow_factory() as uow:
            entry = await self._require_owner(uow, user_id, entry_id)
            subtree_bytes = await uow.drive.sum_subtree_bytes(entry_id)
            file_ids = await uow.drive.list_file_ids(entry_id)
            files = []
            for file_id in file_ids:
                file_info = await uow.file.get_by_id(file_id)
                if file_info is not None:
                    files.append(file_info)
            for file_info in files:
                try:
                    await self._file_storage.delete_object(file_info.key)
                except Exception as e:
                    logger.warning(
                        f"Drive object delete failed, cleanup later: entry={entry_id}, "
                        f"file={file_info.id}, key={file_info.key}, error={e}"
                    )
            await uow.drive.delete_entry(entry_id)
            for file_info in files:
                await uow.file.delete(file_info.id)
            await uow.drive.add_usage(entry.owner_id, -subtree_bytes)

    async def set_favorite(
            self, user_id: str, entry_id: str, favorite: bool,
    ) -> None:
        """收藏或取消收藏节点

        Args:
            user_id: 当前用户
            entry_id: 节点 ID
            favorite: True=收藏，False=取消
        """
        async with self._uow_factory() as uow:
            await self._require_entry_permission(uow, user_id, entry_id, PERMISSION_VIEWER)
            await uow.drive.set_favorite(user_id, entry_id, favorite)
