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

"""文件库领域模型。

定义文件库树节点、文本正文、站内共享、外链、收藏与配额用量模型。
所有持久化时间字段为 naive datetime，与数据库 TIMESTAMP WITHOUT TIME ZONE 对齐。
"""
import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field

ENTRY_TYPE_FOLDER = "folder"
ENTRY_TYPE_FILE = "file"

CONTENT_KIND_MARKDOWN = "markdown"
CONTENT_KIND_HTML = "html"
CONTENT_KIND_TEXT = "text"
CONTENT_KIND_BINARY = "binary"

INDEX_STATUS_READY = "ready"
INDEX_STATUS_FAILED = "failed"

PERMISSION_VIEWER = "viewer"
PERMISSION_EDITOR = "editor"
PERMISSION_OWNER = "owner"

SHARE_PERMISSIONS = (PERMISSION_VIEWER, PERMISSION_EDITOR)


class DriveEntry(BaseModel):
    """文件库树节点。

    文件夹与文件共用一张表：`entry_type` 区分类型，`parent_id` 构成无限层级树。
    二进制文件通过 `file_id` 指向既有 files 表；文本文件正文存 DriveContent。
    """
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))  # 节点id
    owner_id: str                                              # 归属用户
    parent_id: Optional[str] = None                            # 父文件夹(null=根)
    entry_type: str = ENTRY_TYPE_FILE                          # 类型: folder/file
    name: str                                                  # 名称
    extension: str = ""                                        # 扩展名(不含点)
    mime_type: str = ""                                        # MIME 类型
    size_bytes: int = 0                                        # 占用字节数
    file_id: Optional[str] = None                              # 二进制对象: files.id
    content_kind: str = CONTENT_KIND_BINARY                    # markdown/html/text/binary
    content_hash: str = ""                                     # 文本正文哈希(导出复用)
    index_status: str = INDEX_STATUS_READY                     # 检索索引状态
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)

    @property
    def is_folder(self) -> bool:
        """是否为文件夹节点"""
        return self.entry_type == ENTRY_TYPE_FOLDER


class DriveContent(BaseModel):
    """文件库文本正文。

    仅文本类节点(markdown/html/text)拥有正文；二进制节点抽取的纯文本也存这里，
    供全文检索与预览使用。
    """
    entry_id: str                                              # 所属节点
    text_content: str = ""                                     # 正文/抽取文本
    char_count: int = 0                                        # 正文字符数
    updated_at: datetime = Field(default_factory=datetime.now)


class DriveShare(BaseModel):
    """站内共享记录。"""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))  # 共享id
    entry_id: str                                              # 被共享节点
    grantee_user_id: str                                       # 被授权用户
    permission: str = PERMISSION_VIEWER                        # viewer/editor
    created_by: str                                            # 授权人
    created_at: datetime = Field(default_factory=datetime.now)


class DriveShareLink(BaseModel):
    """外链分享记录(只读)。"""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))  # 外链id
    entry_id: str                                              # 被分享节点
    token: str                                                 # 外链令牌
    permission: str = PERMISSION_VIEWER                        # 固定只读
    expires_at: Optional[datetime] = None                      # 过期时间(null=永久)
    password_hash: str = ""                                    # 访问密码哈希
    revoked_at: Optional[datetime] = None                      # 撤销时间
    created_by: str                                            # 创建人
    created_at: datetime = Field(default_factory=datetime.now)

    @property
    def is_active(self) -> bool:
        """外链是否仍然有效(未撤销且未过期)"""
        if self.revoked_at is not None:
            return False
        return self.expires_at is None or self.expires_at > datetime.now()


class DriveFavorite(BaseModel):
    """用户收藏记录。"""
    user_id: str                                               # 收藏人
    entry_id: str                                              # 被收藏节点
    created_at: datetime = Field(default_factory=datetime.now)


class DriveUsage(BaseModel):
    """用户资料库用量。"""
    user_id: str                                               # 用户id
    used_bytes: int = 0                                        # 已用字节数
    updated_at: datetime = Field(default_factory=datetime.now)


class DriveQuota(BaseModel):
    """用户云空间配额。

    `quota_bytes` 为 0 表示不限量；全局默认值由系统设置的
    `library_config.default_quota_bytes` 提供。
    """
    user_id: str                                               # 用户id
    quota_bytes: int = 0                                       # 配额字节数(0=不限)
    updated_by: str = ""                                       # 最后修改人
    updated_at: datetime = Field(default_factory=datetime.now)
