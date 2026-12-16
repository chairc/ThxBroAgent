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

"""技能中心Postgres仓储实现

说明:
- 统一技能/版本/资源/用户状态存储, 版本不可变
- 列表默认排除 archived; 个人技能通过 owner_user_id 过滤
- 统计按稳定 skill_id 聚合, 兼容旧 skill_usages 记录
"""
import hashlib
from typing import Optional


from app.domain.skills.models.skill_catalog import (
    SKILL_REVIEW_APPROVED,
    SkillAsset,
    SkillRecord,
    SkillUserState,
    SkillVersion,
)
from app.infrastructure.persistence.skills.models.skill_catalog import (
    SkillAssetModel,
    SkillModel,
    SkillUserStateModel,
    SkillVersionModel,
)


def content_hash(text: str) -> str:
    """计算内容摘要哈希

    Args:
        text: 参数
    """
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()

def _row_to_version(row: SkillVersionModel) -> SkillVersion:
    return SkillVersion(
        id=row.id,
        skill_id=row.skill_id,
        version_no=row.version_no,
        content=row.content or "",
        body=row.body or "",
        metadata=dict(row.metadata_json or {}),
        content_hash=row.content_hash or "",
        author_user_id=row.author_user_id or "",
        change_note=row.change_note or "",
        review_status=row.review_status or "approved",
        created_at=row.created_at,
    )

def _row_to_asset(row: SkillAssetModel, with_content: bool = True) -> SkillAsset:
    return SkillAsset(
        id=row.id,
        skill_id=row.skill_id,
        version_id=row.version_id,
        relative_path=row.relative_path,
        media_type=row.media_type or "text/plain",
        content_hash=row.content_hash or "",
        content=(row.content or "") if with_content else None,
        content_encoding=row.content_encoding or "text",
        storage_url=row.storage_url or "",
        size_bytes=int(row.size_bytes or 0),
        created_at=row.created_at,
    )

def _row_to_state(row: SkillUserStateModel) -> SkillUserState:
    return SkillUserState(
        user_id=row.user_id,
        skill_id=row.skill_id,
        installed=bool(row.installed),
        enabled=bool(row.enabled),
        favorite=bool(row.favorite),
        installed_at=row.installed_at,
        favorited_at=row.favorited_at,
        updated_at=row.updated_at,
    )

def _row_to_record(
        row: SkillModel,
        version: Optional[SkillVersionModel] = None,
        include_content: bool = True,
) -> SkillRecord:
    body = (version.body or "") if version is not None else ""
    raw = (version.content or "") if version is not None else ""
    return SkillRecord(
        id=row.id,
        name=row.name,
        description=row.description or "",
        category=row.category or "",
        tags=list(row.tags or []),
        keywords=list(row.keywords or []),
        file_extensions=list(row.file_extensions or []),
        scope=row.scope or "personal",
        source_type=row.source_type or "user_created",
        status=row.status or "published",
        visibility=row.visibility or "private",
        owner_user_id=row.owner_user_id or "",
        enabled=bool(row.enabled),
        current_version_id=row.current_version_id,
        current_version_no=int(row.current_version_no or 0),
        content_hash=row.content_hash or "",
        source_session_id=row.source_session_id or "",
        source_message_id=row.source_message_id or "",
        review_status=row.review_status or SKILL_REVIEW_APPROVED,
        review_reason=row.review_reason or "",
        reviewed_by=row.reviewed_by or "",
        reviewed_at=row.reviewed_at,
        submitted_at=row.submitted_at,
        metadata=dict(row.metadata_json or {}),
        requires=dict(row.requires_json or {}),
        dependency=dict(row.dependency_json or {}),
        content=body if include_content else "",
        raw_content=raw if include_content else "",
        created_at=row.created_at,
        updated_at=row.updated_at,
    )

