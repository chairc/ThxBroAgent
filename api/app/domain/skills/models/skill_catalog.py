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

"""技能中心领域模型 - 统一技能、版本、资源、用户状态与统计读模型

设计要点:
- 技能以稳定 skill_id 标识, 名称仅作展示/路由; 版本记录不可变
- scope(归属/可见范围)与 source_type(来源)解耦, 支持
  "个人拥有的对话总结技能"等组合
- 版本保存完整 SKILL.md 内容, body 为运行时可注入正文
- 资源(scripts/references/assets)随版本保存, 运行时可同步到沙箱
"""
from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


# ── 枚举取值(字符串常量, 与既有代码风格一致) ─────────────────
# 系统技能
SKILL_SCOPE_SYSTEM = "system"
# 个人技能
SKILL_SCOPE_PERSONAL = "personal"
# 公共技能
SKILL_SCOPE_PUBLIC = "public"
# 工作空间技能
SKILL_SCOPE_WORKSPACE = "workspace"

SKILL_SOURCE_BUILTIN = "builtin"
SKILL_SOURCE_USER_CREATED = "user_created"
SKILL_SOURCE_CONVERSATION = "conversation_summary"
SKILL_SOURCE_IMPORTED = "imported"

SKILL_STATUS_DRAFT = "draft"
SKILL_STATUS_PUBLISHED = "published"
SKILL_STATUS_ARCHIVED = "archived"

SKILL_VISIBILITY_PRIVATE = "private"

# 审核状态(D3): personal 转公开需提交审核, 通过后他人可见
SKILL_REVIEW_DRAFT = "draft"
SKILL_REVIEW_PENDING = "pending"
SKILL_REVIEW_APPROVED = "approved"
SKILL_REVIEW_REJECTED = "rejected"


class SkillRecord(BaseModel):
    """技能主记录(当前版本正文按需加载)"""
    id: str
    name: str
    description: str = ""
    category: str = ""
    tags: List[str] = Field(default_factory=list)
    keywords: List[str] = Field(default_factory=list)
    file_extensions: List[str] = Field(default_factory=list)
    scope: str = SKILL_SCOPE_PERSONAL
    source_type: str = SKILL_SOURCE_USER_CREATED
    status: str = SKILL_STATUS_PUBLISHED
    visibility: str = SKILL_VISIBILITY_PRIVATE
    owner_user_id: str = ""
    enabled: bool = True
    current_version_id: Optional[str] = None
    current_version_no: int = 0
    content_hash: str = ""
    source_session_id: str = ""
    source_message_id: str = ""
    metadata: Dict[str, Any] = Field(default_factory=dict)
    requires: Dict[str, Any] = Field(default_factory=dict)
    dependency: Dict[str, Any] = Field(default_factory=dict)
    # 审核状态(D3): 决定 public 技能是否对他人可见
    review_status: str = SKILL_REVIEW_APPROVED
    review_reason: str = ""
    reviewed_by: str = ""
    reviewed_at: Optional[datetime] = None
    submitted_at: Optional[datetime] = None
    # 当前版本正文(body)与完整SKILL.md(详情/编辑场景)
    content: str = ""
    raw_content: str = ""
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class SkillVersion(BaseModel):
    """技能版本(不可变): 完整SKILL.md + 解析元数据 + 内容摘要"""
    id: str
    skill_id: str
    version_no: int
    content: str = ""            # 完整SKILL.md(frontmatter+正文)
    body: str = ""               # 运行时可注入正文
    metadata: Dict[str, Any] = Field(default_factory=dict)
    content_hash: str = ""
    author_user_id: str = ""
    change_note: str = ""
    review_status: str = "approved"  # draft/approved/rejected
    created_at: Optional[datetime] = None


class SkillAsset(BaseModel):
    """技能包资源文件(脚本/模板/参考资料等)"""
    id: str
    skill_id: str
    version_id: str
    relative_path: str
    media_type: str = "text/plain"
    content_hash: str = ""
    content: Optional[str] = None       # 文本内容或base64
    content_encoding: str = "text"      # text/base64
    storage_url: str = ""
    size_bytes: int = 0
    created_at: Optional[datetime] = None


class SkillAssetMeta(BaseModel):
    """资源清单项(不含内容, 列表/校验用)"""
    relative_path: str
    media_type: str = "text/plain"
    content_hash: str = ""
    size_bytes: int = 0


class SkillUserState(BaseModel):
    """用户与技能关系: 安装/启用/收藏"""
    user_id: str
    skill_id: str
    installed: bool = False
    enabled: bool = True
    favorite: bool = False
    installed_at: Optional[datetime] = None
    favorited_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class SkillStats(BaseModel):
    """技能统计口径(安装量优先于下载量)"""
    uses: int = 0
    tool_success_rate: float = 0.0
    session_done_rate: float = 0.0
    installs: int = 0
    favorites: int = 0


class SkillListEntry(BaseModel):
    """技能列表条目(主记录+统计+当前用户状态)"""
    skill: SkillRecord
    stats: SkillStats = Field(default_factory=SkillStats)
    state: Optional[SkillUserState] = None


class SkillPackageParseResult(BaseModel):
    """技能包解析/校验结果(上传预览)"""
    valid: bool = False
    name: str = ""
    description: str = ""
    category: str = ""
    tags: List[str] = Field(default_factory=list)
    keywords: List[str] = Field(default_factory=list)
    file_extensions: List[str] = Field(default_factory=list)
    content: str = ""            # SKILL.md全文
    body: str = ""               # 正文
    metadata: Dict[str, Any] = Field(default_factory=dict)
    assets: List[SkillAssetMeta] = Field(default_factory=list)
    errors: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
