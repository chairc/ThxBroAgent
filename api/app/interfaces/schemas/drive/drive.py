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

"""文件库请求/响应 Schema。"""
from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field


class DriveEntryItem(BaseModel):
    """文件库树节点条目"""
    entry_id: str = Field(..., description="节点 ID")
    parent_id: Optional[str] = Field(default=None, description="父目录 ID(null=根目录)")
    entry_type: str = Field(..., description="类型: folder/file")
    name: str = Field(..., description="名称")
    extension: str = Field(default="", description="扩展名")
    mime_type: str = Field(default="", description="MIME 类型")
    size_bytes: int = Field(default=0, description="占用字节数")
    content_kind: str = Field(default="binary", description="markdown/html/text/binary")
    index_status: str = Field(default="ready", description="检索索引状态")
    created_at: datetime = Field(..., description="创建时间")
    updated_at: datetime = Field(..., description="更新时间")


class ListDriveEntriesResponse(BaseModel):
    """文件库列表响应"""
    entries: List[DriveEntryItem] = Field(default_factory=list)
    total: int = 0


class DriveFolderCreateRequest(BaseModel):
    """创建文件夹请求"""
    name: str = Field(..., min_length=1, max_length=512, description="文件夹名称")
    parent_id: Optional[str] = Field(default=None, description="父目录 ID(null=根目录)")


class DriveFolderCreateResponse(BaseModel):
    """创建文件夹响应"""
    entry_id: str = Field(..., description="新建文件夹 ID")


class DriveEntryUpdateRequest(BaseModel):
    """重命名/移动请求"""
    name: Optional[str] = Field(
        default=None, min_length=1, max_length=512, description="新名称(不传表示不修改)",
    )
    parent_id: Optional[str] = Field(
        default=None, description="新父目录; 显式传 null 表示移到根目录",
    )


class DriveUsageResponse(BaseModel):
    """云空间用量响应"""
    used_bytes: int = Field(default=0, description="已用字节数")
    quota_bytes: int = Field(default=0, description="配额字节数(0=不限)")
    file_count: int = Field(default=0, description="文件数量")


class DriveTextFileCreateRequest(BaseModel):
    """新建文本文件请求"""
    name: str = Field(..., min_length=1, max_length=512, description="文件名(无扩展名时按格式补全)")
    format: Literal["markdown", "html", "text"] = Field(..., description="文件格式")
    parent_id: Optional[str] = Field(default=None, description="父目录 ID(null=根目录)")
    content: str = Field(default="", description="初始正文")


class DriveContentResponse(BaseModel):
    """文本正文响应"""
    entry_id: str = Field(..., description="节点 ID")
    text_content: str = Field(default="", description="正文")
    char_count: int = Field(default=0, description="正文字符数")
    updated_at: datetime = Field(..., description="节点版本时间(乐观锁基准)")


class DriveContentSaveRequest(BaseModel):
    """保存文本正文请求"""
    content: str = Field(..., description="新正文")
    base_updated_at: datetime = Field(..., description="客户端基于的版本时间")


class DriveAttachmentItem(BaseModel):
    """加入对话所需的文件快照"""
    file_id: str = Field(..., description="文件 ID")
    filename: str = Field(..., description="文件名")
    extension: str = Field(default="", description="扩展名")
    mime_type: str = Field(default="", description="MIME 类型")
    size: int = Field(default=0, description="文件大小(字节)")


class DriveSearchResponse(BaseModel):
    """文件库检索响应"""
    entries: List[DriveEntryItem] = Field(default_factory=list)
    total: int = 0


class DriveFavoriteRequest(BaseModel):
    """收藏请求"""
    favorite: bool = Field(..., description="True=收藏，False=取消")


class DriveAgentGrantRequest(BaseModel):
    """Agent 协同写入授权请求"""
    session_id: str = Field(..., min_length=1, max_length=255, description="会话 ID")


class DriveShareItem(BaseModel):
    """站内共享条目"""
    share_id: str = Field(..., description="共享 ID")
    entry_id: str = Field(..., description="节点 ID")
    grantee_user_id: str = Field(..., description="被授权用户")
    permission: str = Field(..., description="viewer/editor")
    created_by: str = Field(..., description="授权人")
    created_at: datetime = Field(..., description="创建时间")


class ListDriveSharesResponse(BaseModel):
    """站内共享列表响应"""
    shares: List[DriveShareItem] = Field(default_factory=list)


class DriveShareCreateRequest(BaseModel):
    """新增站内共享请求"""
    grantee_user_id: str = Field(..., min_length=1, description="被授权用户 ID")
    permission: Literal["viewer", "editor"] = Field(default="viewer", description="权限")


class DriveShareLinkCreateRequest(BaseModel):
    """创建外链请求"""
    expires_at: Optional[datetime] = Field(default=None, description="过期时间(null=永久)")
    password: str = Field(default="", max_length=128, description="访问密码(空=无密码)")


class DriveShareLinkItem(BaseModel):
    """外链条目"""
    link_id: str = Field(..., description="外链 ID")
    entry_id: str = Field(..., description="节点 ID")
    token: str = Field(..., description="外链令牌")
    permission: str = Field(default="viewer", description="固定只读")
    expires_at: Optional[datetime] = Field(default=None, description="过期时间")
    has_password: bool = Field(default=False, description="是否设置访问密码")
    revoked_at: Optional[datetime] = Field(default=None, description="撤销时间")
    created_at: datetime = Field(..., description="创建时间")


class ListDriveShareLinksResponse(BaseModel):
    """外链列表响应"""
    links: List[DriveShareLinkItem] = Field(default_factory=list)


class DrivePublicMetaResponse(BaseModel):
    """外链公开元信息"""
    name: str = Field(..., description="文件名")
    extension: str = Field(default="", description="扩展名")
    mime_type: str = Field(default="", description="MIME 类型")
    size_bytes: int = Field(default=0, description="文件大小(字节)")
    updated_at: datetime = Field(..., description="更新时间")
    has_password: bool = Field(default=False, description="是否需要访问密码")
