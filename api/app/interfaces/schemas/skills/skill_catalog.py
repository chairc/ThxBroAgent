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

"""技能中心请求/响应Schema"""
from datetime import datetime
from typing import Dict, List, Optional

from pydantic import BaseModel, Field


class SkillStatsItem(BaseModel):
    """技能统计条目
    """
    uses: int = 0
    tool_success_rate: float = 0.0
    session_done_rate: float = 0.0
    installs: int = 0
    favorites: int = 0


class SkillStateItem(BaseModel):
    """技能状态条目
    """
    installed: bool = False
    enabled: bool = True
    favorite: bool = False


class SkillItem(BaseModel):
    """技能条目
    """
    skill_id: str
    name: str
    description: str = ""
    category: str = ""
    tags: List[str] = Field(default_factory=list)
    keywords: List[str] = Field(default_factory=list)
    file_extensions: List[str] = Field(default_factory=list)
    scope: str = "personal"
    owner_user_id: str = ""
    source_type: str = "user_created"
    status: str = "published"
    visibility: str = "private"
    enabled: bool = True
    current_version_no: int = 0
    current_version_id: Optional[str] = None
    source_session_id: str = ""
    source_message_id: str = ""
    content: Optional[str] = None
    raw_content: Optional[str] = None
    review_status: str = "approved"
    review_reason: str = ""
    reviewed_at: Optional[datetime] = None
    submitted_at: Optional[datetime] = None
    stats: SkillStatsItem = Field(default_factory=SkillStatsItem)
    state: SkillStateItem = Field(default_factory=SkillStateItem)
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class ListSkillResponse(BaseModel):
    """技能列表响应
    """
    skills: List[SkillItem] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 20


class SkillVersionItem(BaseModel):
    """技能版本条目
    """
    version_id: str
    skill_id: str
    version_no: int
    content: Optional[str] = None
    body: Optional[str] = None
    metadata: Dict = Field(default_factory=dict)
    content_hash: str = ""
    change_note: str = ""
    review_status: str = "approved"
    created_at: Optional[datetime] = None


class ListVersionResponse(BaseModel):
    """版本列表响应
    """
    versions: List[SkillVersionItem] = Field(default_factory=list)
    total: int = 0


class SkillAssetItem(BaseModel):
    """技能资产条目
    """
    relative_path: str
    media_type: str = "text/plain"
    content_hash: str = ""
    size_bytes: int = 0


class ListAssetResponse(BaseModel):
    """资产列表响应
    """
    assets: List[SkillAssetItem] = Field(default_factory=list)
    total: int = 0


class CreateSkillRequest(BaseModel):
    """创建技能请求
    """
    name: str = Field(..., min_length=1, max_length=64)
    description: str = Field(..., min_length=1, max_length=60)
    content: str = Field(..., min_length=1)
    category: str = ""
    tags: List[str] = Field(default_factory=list)
    keywords: List[str] = Field(default_factory=list)
    file_extensions: List[str] = Field(default_factory=list)


class UpdateSkillRequest(BaseModel):
    """更新技能请求
    """
    description: Optional[str] = Field(default=None, max_length=60)
    content: Optional[str] = None
    category: Optional[str] = None
    keywords: Optional[List[str]] = None
    file_extensions: Optional[List[str]] = None
    change_note: str = "编辑技能"


class EnableSkillRequest(BaseModel):
    """启用技能请求
    """
    enabled: bool = True


class InstallSkillResponse(BaseModel):
    """安装技能响应
    """
    skill_id: str
    installed: bool = False
    enabled: bool = True


class FavoriteSkillResponse(BaseModel):
    """收藏技能响应
    """
    skill_id: str
    favorite: bool = False


class RollbackResponse(BaseModel):
    """回滚响应
    """
    skill_id: str
    version_id: str
    version_no: int


class PackageParseResponse(BaseModel):
    """包解析响应
    """
    valid: bool = False
    name: str = ""
    description: str = ""
    category: str = ""
    tags: List[str] = Field(default_factory=list)
    keywords: List[str] = Field(default_factory=list)
    file_extensions: List[str] = Field(default_factory=list)
    body: str = ""
    content: str = ""
    metadata: Dict = Field(default_factory=dict)
    assets: List[SkillAssetItem] = Field(default_factory=list)
    errors: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)


class ExtractDraftRequest(BaseModel):
    """提取草稿请求
    """
    session_id: str
    message_id: str = ""


class ExtractDraftResponse(BaseModel):
    """提取草稿响应
    """
    name: str
    description: str
    content: str
    source_session_id: str
    source_message_id: str = ""
    source_type: str = "conversation_summary"
    warnings: List[str] = Field(default_factory=list)


class SaveDraftRequest(BaseModel):
    """保存草稿请求
    """
    session_id: str
    message_id: str = ""
    name: str = Field(..., min_length=1, max_length=64)
    description: str = Field(..., min_length=1, max_length=60)
    content: str = Field(..., min_length=1)