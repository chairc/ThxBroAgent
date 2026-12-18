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

"""文件库应用服务。

编排文件库树节点的创建、查询、重命名、移动与删除；所有写操作通过
uow_factory 创建独立工作单元，归属与权限校验在本服务内完成。
"""
import hashlib
import logging
import os.path
import secrets
from datetime import datetime, timezone
from io import BytesIO
from typing import BinaryIO, Callable, List, Optional, Tuple

from fastapi import UploadFile

from app.application.errors.exceptions import (
    BadRequestError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    PayloadTooLargeError,
    QuotaExceededError,
    ServiceUnavailableError,
    TooManyRequestsError,
)
from app.core.config import get_settings
from app.core.features import is_library_quota_enforce_enabled
from app.core.i18n import localized
from app.core.security import hash_password, verify_password
from app.core.system_settings import get_override
from app.domain.drive.models.drive import (
    CONTENT_KIND_BINARY,
    CONTENT_KIND_HTML,
    CONTENT_KIND_MARKDOWN,
    CONTENT_KIND_TEXT,
    ENTRY_TYPE_FILE,
    ENTRY_TYPE_FOLDER,
    INDEX_STATUS_FAILED,
    INDEX_STATUS_READY,
    PERMISSION_EDITOR,
    PERMISSION_VIEWER,
    SHARE_PERMISSIONS,
    DriveContent,
    DriveEntry,
    DriveQuota,
    DriveShare,
    DriveShareLink,
    DriveUsage,
)
from app.domain.drive.services.permissions import (
    has_permission,
    is_owner,
    resolve_permission,
)
from app.domain.drive.services.write_grants import grant_agent_write as write_agent_grant
from app.domain.files.models.file import File
from app.domain.files.utils.filename_utils import FilenameUtils
from app.domain.knowledge.parsing.binary_extractors import (
    extract_text,
    is_binary_extractable,
)
from app.domain.knowledge.text.cjk_tokenizer import join_tokens, tokenize
from app.domain.ports.runtime.providers import get_redis
from app.domain.ports.storage.file_storage import FileStorage
from app.domain.ports.storage.uow import IUnitOfWork

logger = logging.getLogger(__name__)

MAX_ENTRY_NAME_LENGTH = 512

# 单个文件入库的检索文本上限(避免超大正文生成过长 tsvector)
MAX_INDEX_CHARS = 200_000

# 单个文本文件正文上限(字符)
MAX_CONTENT_CHARS = 2 * 1024 * 1024

# 检索返回上限
MAX_SEARCH_LIMIT = 100

# 外链公开访问限流(每令牌+IP每分钟)
PUBLIC_LINK_RATE_LIMIT_PER_MINUTE = 60

# 新建文本文件: 格式 → (正文类型, 默认扩展名)
TEXT_FORMAT_CONFIG = {
    "markdown": (CONTENT_KIND_MARKDOWN, ".md"),
    "html": (CONTENT_KIND_HTML, ".html"),
    "text": (CONTENT_KIND_TEXT, ".txt"),
}

_MARKDOWN_EXTENSIONS = {".md", ".markdown"}
_HTML_EXTENSIONS = {".html", ".htm"}
_TEXT_EXTENSIONS = {".txt"}


def normalize_utc(dt: datetime) -> datetime:
    """将时间统一为 naive UTC，用于乐观锁比较

    Args:
        dt: 任意时区标识的时间
    """
    if dt.tzinfo is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def resolve_content_kind(filename: str) -> str:
    """按扩展名判断文件库正文类型

    Args:
        filename: 文件名

    Returns:
        markdown / html / text / binary
    """
    extension = os.path.splitext(filename)[1].lower()
    if extension in _MARKDOWN_EXTENSIONS:
        return CONTENT_KIND_MARKDOWN
    if extension in _HTML_EXTENSIONS:
        return CONTENT_KIND_HTML
    if extension in _TEXT_EXTENSIONS:
        return CONTENT_KIND_TEXT
    return CONTENT_KIND_BINARY


def normalize_entry_name(name: str) -> str:
    """校验并规范化节点名称

    Args:
        name: 原始名称

    Returns:
        去除首尾空白后的名称

    Raises:
        BadRequestError: 名称为空或包含路径分隔符
    """
    value = (name or "").strip()
    if not value:
        raise BadRequestError(localized("Entry name cannot be empty"))
    if "/" in value or "\\" in value or value in {".", ".."}:
        raise BadRequestError(localized("Entry name cannot contain path separators"))
    return value


class DriveService:
    """文件库服务"""

    def __init__(
            self,
            uow_factory: Callable[[], IUnitOfWork],
            file_storage: FileStorage,
    ) -> None:
        """构造函数

        Args:
            uow_factory: 工作单元工厂
            file_storage: 对象存储适配器
        """
        self._uow_factory = uow_factory
        self._file_storage = file_storage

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

    async def get_usage(self, user_id: str) -> Tuple[DriveUsage, int, int]:
        """读取用量、配额与文件数

        Args:
            user_id: 当前用户

        Returns:
            (用量, 配额字节, 文件数)；配额为 0 表示不限
        """
        async with self._uow_factory() as uow:
            usage = await uow.drive.get_usage(user_id)
            quota_bytes = await self._resolve_quota(uow, user_id)
            file_count, _ = await uow.drive.sum_entry_sizes(user_id)
            return usage, quota_bytes, file_count

    async def ensure_capacity(self, user_id: str, delta_bytes: int) -> None:
        """校验用户是否有足够云空间(知识库等跨域写入使用)

        Args:
            user_id: 用户 ID
            delta_bytes: 预计新增字节

        Raises:
            QuotaExceededError: 超出配额
        """
        if delta_bytes <= 0 or not is_library_quota_enforce_enabled():
            return
        async with self._uow_factory() as uow:
            await self._ensure_capacity_in_uow(uow, user_id, delta_bytes)

    async def add_usage(self, user_id: str, delta_bytes: int) -> None:
        """累加用户用量(知识库等跨域写入使用)

        Args:
            user_id: 用户 ID
            delta_bytes: 增量字节(可为负)
        """
        if delta_bytes == 0:
            return
        async with self._uow_factory() as uow:
            await uow.drive.add_usage(user_id, delta_bytes)

    async def recompute_usage(self, user_id: str) -> DriveUsage:
        """按文件库与知识库实际占用重算用户用量

        Args:
            user_id: 用户 ID
        """
        async with self._uow_factory() as uow:
            knowledge_bytes = await uow.knowledge.sum_document_bytes(user_id)
            return await uow.drive.recompute_usage(user_id, extra_bytes=knowledge_bytes)

    async def set_user_quota(
            self, user_id: str, quota_bytes: int, updated_by: str,
    ) -> DriveQuota:
        """设置单用户配额覆盖值

        Args:
            user_id: 目标用户
            quota_bytes: 配额字节(0=不限)
            updated_by: 修改人
        """
        async with self._uow_factory() as uow:
            return await uow.drive.set_quota(
                user_id, max(int(quota_bytes), 0), updated_by,
            )

    async def _collect_user_quotas(self, query: str = "") -> List[dict]:
        """收集用户用量与配额并按已用空间倒序排列

        Args:
            query: 用户名/手机号/邮箱模糊匹配

        Returns:
            用户配额字典列表(全量)
        """
        keyword = (query or "").strip().lower()
        async with self._uow_factory() as uow:
            users = await uow.user.get_all()
            rows = []
            for user in users:
                if keyword and not any(
                        keyword in (value or "").lower()
                        for value in (user.username, user.phone, user.email or "")
                ):
                    continue
                usage = await uow.drive.get_usage(user.id)
                quota_bytes = await self._resolve_quota(uow, user.id)
                file_count, _ = await uow.drive.sum_entry_sizes(user.id)
                rows.append({
                    "user_id": user.id,
                    "username": user.username,
                    "phone": user.phone,
                    "email": user.email or "",
                    "used_bytes": usage.used_bytes,
                    "quota_bytes": quota_bytes,
                    "file_count": file_count,
                })
        rows.sort(key=lambda item: item["used_bytes"], reverse=True)
        return rows

    async def list_user_quotas(self, query: str = "", limit: int = 100) -> List[dict]:
        """管理端：列出用户的用量与配额

        Args:
            query: 用户名/手机号/邮箱模糊匹配
            limit: 返回上限
        """
        rows = await self._collect_user_quotas(query)
        return rows[:max(1, min(limit, 500))]

    async def list_user_quotas_page(
            self, query: str = "", page: int = 1, page_size: int = 20,
    ) -> Tuple[List[dict], int]:
        """管理端：分页列出用户的用量与配额

        Args:
            query: 用户名/手机号/邮箱模糊匹配
            page: 页码(从1开始)
            page_size: 每页数量

        Returns:
            (当前页配额列表, 总条数)
        """
        rows = await self._collect_user_quotas(query)
        total = len(rows)
        start = (max(1, page) - 1) * page_size
        return rows[start:start + page_size], total

    async def grant_agent_write(
            self, user_id: str, entry_id: str, session_id: str,
    ) -> None:
        """授权 Agent 在本会话内写入指定文件

        Args:
            user_id: 当前用户
            entry_id: 节点 ID
            session_id: 会话 ID
        """
        async with self._uow_factory() as uow:
            await self._require_entry_permission(uow, user_id, entry_id, PERMISSION_EDITOR)
        if not await write_agent_grant(session_id, entry_id):
            raise ServiceUnavailableError(
                localized("The write grant service is unavailable")
            )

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

    async def list_shares(self, user_id: str, entry_id: str) -> List[DriveShare]:
        """列出节点的站内共享(仅所有者)

        Args:
            user_id: 当前用户
            entry_id: 节点 ID
        """
        async with self._uow_factory() as uow:
            await self._require_owner(uow, user_id, entry_id)
            return await uow.drive.list_shares(entry_id)

    async def add_share(
            self,
            user_id: str,
            entry_id: str,
            grantee_user_id: str,
            permission: str,
    ) -> DriveShare:
        """新增或更新站内共享(仅所有者)

        Args:
            user_id: 当前用户
            entry_id: 节点 ID
            grantee_user_id: 被授权用户
            permission: viewer / editor
        """
        if permission not in SHARE_PERMISSIONS:
            raise BadRequestError(
                localized("Unsupported share permission: {permission}", permission=permission)
            )
        if grantee_user_id == user_id:
            raise BadRequestError(localized("You cannot share an entry with yourself"))

        async with self._uow_factory() as uow:
            await self._require_owner(uow, user_id, entry_id)
            grantee = await uow.user.get_by_id(grantee_user_id)
            if grantee is None:
                raise NotFoundError(
                    localized("User [{user_id}] not found", user_id=grantee_user_id)
                )
            share = DriveShare(
                entry_id=entry_id,
                grantee_user_id=grantee_user_id,
                permission=permission,
                created_by=user_id,
            )
            await uow.drive.save_share(share)
            return share

    async def remove_share(
            self, user_id: str, entry_id: str, grantee_user_id: str,
    ) -> None:
        """移除站内共享(仅所有者)

        Args:
            user_id: 当前用户
            entry_id: 节点 ID
            grantee_user_id: 被授权用户
        """
        async with self._uow_factory() as uow:
            await self._require_owner(uow, user_id, entry_id)
            await uow.drive.delete_share(entry_id, grantee_user_id)

    async def create_share_link(
            self,
            user_id: str,
            entry_id: str,
            expires_at: Optional[datetime] = None,
            password: str = "",
    ) -> DriveShareLink:
        """创建外链分享(仅所有者，仅单文件只读)

        Args:
            user_id: 当前用户
            entry_id: 节点 ID
            expires_at: 过期时间(null=永久)
            password: 访问密码(空=无密码)
        """
        if expires_at is not None:
            normalized_expiry = normalize_utc(expires_at)
            if normalized_expiry <= datetime.now():
                raise BadRequestError(
                    localized("The expiration time must be in the future")
                )
        async with self._uow_factory() as uow:
            entry = await self._require_owner(uow, user_id, entry_id)
            if entry.is_folder:
                raise BadRequestError(localized("Only files can be shared externally"))
            link = DriveShareLink(
                entry_id=entry_id,
                token=secrets.token_urlsafe(32),
                expires_at=normalize_utc(expires_at) if expires_at else None,
                password_hash=hash_password(password) if password else "",
                created_by=user_id,
            )
            await uow.drive.save_share_link(link)
            return link

    async def list_share_links(self, user_id: str, entry_id: str) -> List[DriveShareLink]:
        """列出节点的外链(仅所有者)

        Args:
            user_id: 当前用户
            entry_id: 节点 ID
        """
        async with self._uow_factory() as uow:
            await self._require_owner(uow, user_id, entry_id)
            return await uow.drive.list_share_links(entry_id)

    async def revoke_share_link(self, user_id: str, link_id: str) -> None:
        """撤销外链(仅所有者)

        Args:
            user_id: 当前用户
            link_id: 外链 ID
        """
        async with self._uow_factory() as uow:
            link = await uow.drive.get_share_link(link_id)
            if link is None:
                raise NotFoundError(localized("The share link does not exist"))
            await self._require_owner(uow, user_id, link.entry_id)
            await uow.drive.revoke_share_link(link_id)

    async def resolve_public_link(
            self,
            token: str,
            password: str = "",
            client_ip: str = "",
    ) -> Tuple[DriveShareLink, DriveEntry]:
        """解析外链并校验有效期、密码与限流

        Args:
            token: 外链令牌
            password: 访问密码
            client_ip: 客户端 IP(限流维度)
        """
        await self._enforce_public_rate_limit(token, client_ip)
        async with self._uow_factory() as uow:
            link = await uow.drive.get_share_link_by_token(token)
            if link is None or not link.is_active:
                raise NotFoundError(localized("The share link is invalid or expired"))
            if link.password_hash and not verify_password(
                    password or "", link.password_hash,
            ):
                raise ForbiddenError(localized("The share link password is incorrect"))
            entry = await uow.drive.get_entry(link.entry_id)
            if entry is None or entry.is_folder:
                raise NotFoundError(localized("The share link is invalid or expired"))
            return link, entry

    async def download_public(
            self,
            token: str,
            password: str = "",
            client_ip: str = "",
    ) -> Tuple[BinaryIO, File]:
        """通过外链下载文件

        Args:
            token: 外链令牌
            password: 访问密码
            client_ip: 客户端 IP
        """
        _, entry = await self.resolve_public_link(token, password, client_ip)
        if entry.file_id:
            return await self._file_storage.download_file(entry.file_id)
        async with self._uow_factory() as uow:
            current = await uow.drive.get_entry(entry.id)
            if current is None:
                raise NotFoundError(localized("The share link is invalid or expired"))
            snapshot = await self._create_text_snapshot(uow, current)
        return await self._file_storage.download_file(snapshot.id)

    async def _enforce_public_rate_limit(self, token: str, client_ip: str) -> None:
        """外链公开访问限流(Redis 固定窗口；Redis 异常时降级放行)"""
        try:
            client = get_redis().client
            key = f"drive:share_link:{token}:{client_ip or 'unknown'}"
            count = await client.incr(key)
            if int(count) == 1:
                await client.expire(key, 60)
            if int(count) > PUBLIC_LINK_RATE_LIMIT_PER_MINUTE:
                raise TooManyRequestsError(
                    localized("Too many requests, please try again later")
                )
        except TooManyRequestsError:
            raise
        except Exception as e:
            logger.warning(f"Drive share link rate limit degraded: token={token[:8]}..., error={e}")

    # ==================== 内部辅助 ====================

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
