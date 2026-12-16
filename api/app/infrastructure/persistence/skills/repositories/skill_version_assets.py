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
import uuid
from datetime import datetime
from typing import List, Optional

from sqlalchemy import func, select, update

from app.domain.skills.models.skill_catalog import (
    SkillAsset,
    SkillVersion,
)
from app.infrastructure.persistence.skills.models.skill_catalog import (
    SkillAssetModel,
    SkillModel,
    SkillVersionModel,
)


from app.infrastructure.persistence.skills.repositories.skill_catalog_mapping import (
    _row_to_asset, _row_to_version, content_hash,
)


class SkillVersionAssetsMixin:
    """技能目录仓储的 version assets职责。"""

    async def create_version(
            self,
            skill_id: str,
            version: SkillVersion,
            assets: Optional[List[SkillAsset]] = None,
            change_note: str = "",
            author_user_id: str = "",
            publish: bool = True,
    ) -> SkillVersion:
        """创建版本

        Args:
            skill_id: 技能 ID
            version: 参数
            assets: 参数
            change_note: 参数
            author_user_id: 参数
            publish: 参数
        """
        row = await self.db_session.get(SkillModel, skill_id)
        if row is None:
            raise ValueError(f"技能不存在: {skill_id}")
        max_no = int((await self.db_session.execute(
            select(func.max(SkillVersionModel.version_no)).where(SkillVersionModel.skill_id == skill_id)
        )).scalar() or 0)
        version.id = version.id or str(uuid.uuid4())
        version.skill_id = skill_id
        version.version_no = max_no + 1
        version.content_hash = version.content_hash or content_hash(version.content)
        version.change_note = change_note or version.change_note
        version.author_user_id = author_user_id or version.author_user_id
        await self._insert_version(version)
        await self._insert_assets(skill_id, version.id, assets or [])
        if publish:
            await self.db_session.execute(
                update(SkillModel)
                .where(SkillModel.id == skill_id)
                .values(
                    current_version_id=version.id,
                    current_version_no=version.version_no,
                    content_hash=version.content_hash,
                    metadata_json=version.metadata or {},
                    updated_at=datetime.now(),
                )
            )
        return version

    async def _insert_version(self, version: SkillVersion) -> None:
        self.db_session.add(SkillVersionModel(
            id=version.id,
            skill_id=version.skill_id,
            version_no=version.version_no,
            content=version.content or "",
            body=version.body or "",
            metadata_json=version.metadata or {},
            content_hash=version.content_hash or "",
            author_user_id=version.author_user_id or "",
            change_note=(version.change_note or "")[:500],
            review_status=version.review_status or "approved",
            created_at=version.created_at or datetime.now(),
        ))
        await self.db_session.flush()

    async def _insert_assets(self, skill_id: str, version_id: str, assets: List[SkillAsset]) -> None:
        if not assets:
            return
        self.db_session.add_all([
            SkillAssetModel(
                id=a.id or str(uuid.uuid4()),
                skill_id=skill_id,
                version_id=version_id,
                relative_path=a.relative_path,
                media_type=a.media_type or "text/plain",
                content_hash=a.content_hash or content_hash(a.content or ""),
                content=a.content or "",
                content_encoding=a.content_encoding or "text",
                storage_url=a.storage_url or "",
                size_bytes=int(a.size_bytes or len(a.content or "")),
            )
            for a in assets
        ])
        await self.db_session.flush()

    async def list_versions(self, skill_id: str) -> List[SkillVersion]:
        """列出版本

        Args:
            skill_id: 技能 ID
        """
        rows = (await self.db_session.execute(
            select(SkillVersionModel)
            .where(SkillVersionModel.skill_id == skill_id)
            .order_by(SkillVersionModel.version_no.desc())
        )).scalars().all()
        return [_row_to_version(r) for r in rows]

    async def get_version(self, version_id: str) -> Optional[SkillVersion]:
        """查询版本

        Args:
            version_id: 版本 ID
        """
        row = await self.db_session.get(SkillVersionModel, version_id)
        return _row_to_version(row) if row else None

    async def _resolve_version_id(self, skill_id: str, version_id: Optional[str]) -> Optional[str]:
        if version_id:
            return version_id
        row = await self.db_session.get(SkillModel, skill_id)
        return row.current_version_id if row else None

    async def list_assets(self, skill_id: str, version_id: Optional[str] = None) -> List[SkillAsset]:
        """查询资产列表

        Args:
            skill_id: 技能 ID
            version_id: 版本 ID
        """
        vid = await self._resolve_version_id(skill_id, version_id)
        if not vid:
            return []
        rows = (await self.db_session.execute(
            select(SkillAssetModel).where(
                SkillAssetModel.skill_id == skill_id,
                SkillAssetModel.version_id == vid,
            ).order_by(SkillAssetModel.relative_path)
        )).scalars().all()
        return [_row_to_asset(r, with_content=True) for r in rows]

    async def list_asset_meta(self, skill_id: str, version_id: Optional[str] = None) -> List[SkillAsset]:
        """查询资产元信息

        Args:
            skill_id: 技能 ID
            version_id: 版本 ID
        """
        vid = await self._resolve_version_id(skill_id, version_id)
        if not vid:
            return []
        rows = (await self.db_session.execute(
            select(SkillAssetModel).where(
                SkillAssetModel.skill_id == skill_id,
                SkillAssetModel.version_id == vid,
            ).order_by(SkillAssetModel.relative_path)
        )).scalars().all()
        return [_row_to_asset(r, with_content=False) for r in rows]

    async def read_asset(self, skill_id: str, version_id: str, relative_path: str) -> Optional[SkillAsset]:
        """读取资产内容

        Args:
            skill_id: 技能 ID
            version_id: 版本 ID
            relative_path: 参数
        """
        row = (await self.db_session.execute(
            select(SkillAssetModel).where(
                SkillAssetModel.skill_id == skill_id,
                SkillAssetModel.version_id == version_id,
                SkillAssetModel.relative_path == relative_path,
            ).limit(1)
        )).scalar_one_or_none()
        return _row_to_asset(row, with_content=True) if row else None

