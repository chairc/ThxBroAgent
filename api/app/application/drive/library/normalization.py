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

"""文件库服务共享常量与纯函数辅助。

供各职责 Mixin 共用，避免跨模块循环依赖；对外仍由
`app.application.drive.service` 统一再导出。
"""
import os.path
from datetime import datetime, timezone

from app.application.errors.exceptions import BadRequestError
from app.core.i18n import localized
from app.domain.drive.models.drive import (
    CONTENT_KIND_BINARY,
    CONTENT_KIND_HTML,
    CONTENT_KIND_MARKDOWN,
    CONTENT_KIND_TEXT,
)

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
