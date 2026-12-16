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

"""基于数据库的统一技能仓储(实现 ISkillRepository, 供运行时 SkillService 使用)

设计:
- skills 表为生产环境唯一事实来源, api/skills 仅作迁移回退源
- 只在内存缓存系统/公开技能(不含个人技能), 个人技能由技能沉淀链路单独注入
- 缓存键包含 version_id; 短TTL + 本地写版本号, 多副本变更在秒级窗口内收敛
- 管理端编辑新增版本, 不覆盖历史
"""
import base64
import logging
import time
import zlib
from typing import Dict, List, Optional

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.domain.skills.models.skill import Skill
from app.domain.skills.models.skill_catalog import (
    SKILL_REVIEW_APPROVED,
    SKILL_SCOPE_PUBLIC,
    SKILL_SCOPE_SYSTEM,
    SKILL_STATUS_ARCHIVED,
    SKILL_STATUS_PUBLISHED,
    SkillVersion,
)
from app.domain.skills.repositories.skill_repository import ISkillRepository
from app.domain.skills.authoring.package_parser import compose_skill_markdown
from app.infrastructure.persistence.skills.models.skill_catalog import (
    SkillAssetModel,
    SkillModel,
    SkillVersionModel,
)
from app.infrastructure.persistence.skills.repositories.file_skill_repository import (
    _check_requires,
    _parse_dependency,
    _parse_metadata,
    _parse_requires,
)

logger = logging.getLogger(__name__)

# 缓存TTL: 多副本场景下跨副本变更收敛窗口(版本更新后最迟该窗口内刷新)
_CACHE_TTL_SECONDS = 5.0


class DatabaseSkillRepository(ISkillRepository):
    """数据库技能仓储(系统/公开技能运行时视图)"""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession], ttl_seconds: float = _CACHE_TTL_SECONDS):
        self._session_factory = session_factory
        self._ttl_seconds = ttl_seconds
        self._cache: Dict[str, Skill] = {}
        self._loaded_at: float = 0.0
        self._fingerprint: str = ""
        self._generation: int = 0

    async def get_all(self) -> List[Skill]:
        """查询全部技能
        """
        await self._ensure_fresh()
        return list(self._cache.values())

    async def get_by_name(self, name: str) -> Optional[Skill]:
        """按名称查询技能

        Args:
            name: 名称
        """
        await self._ensure_fresh()
        return self._cache.get(name)

    async def get_all_paged(
            self, page: int = 1, page_size: int = 20, q: str = "",
    ) -> tuple:
        """分页查询技能

        Args:
            page: 页码
            page_size: 每页数量
            q: 搜索关键词
        """
        page = max(1, int(page or 1))
        page_size = min(100, max(1, int(page_size or 20)))
        conditions = [
            SkillModel.scope == SKILL_SCOPE_SYSTEM,
            SkillModel.status != SKILL_STATUS_ARCHIVED,
        ]
        if q:
            like = f"%{q.strip()}%"
            conditions.append(or_(
                SkillModel.name.ilike(like),
                SkillModel.description.ilike(like),
                SkillModel.category.ilike(like),
            ))
        where = and_(*conditions)
        try:
            async with self._session_factory() as session:
                total = int((await session.execute(
                    select(func.count()).select_from(SkillModel).where(where)
                )).scalar() or 0)
                rows = (await session.execute(
                    select(SkillModel)
                    .where(where)
                    .order_by(SkillModel.name)
                    .offset((page - 1) * page_size)
                    .limit(page_size)
                )).scalars().all()
                version_ids = [r.current_version_id for r in rows if r.current_version_id]
                versions = {}
                if version_ids:
                    versions = {
                        v.id: v for v in (await session.execute(
                            select(SkillVersionModel).where(SkillVersionModel.id.in_(version_ids))
                        )).scalars().all()
                    }
                assets: Dict[str, List[str]] = {}
                if version_ids:
                    for a in (await session.execute(
                        select(SkillAssetModel.skill_id, SkillAssetModel.relative_path)
                        .where(SkillAssetModel.version_id.in_(version_ids))
                    )).all():
                        assets.setdefault(a.skill_id, []).append(a.relative_path)
                skills = [
                    self._build_skill(r, versions.get(r.current_version_id), assets.get(r.id, []))
                    for r in rows
                ]
            return skills, total
        except Exception as e:
            logger.warning(f"DB skill paginated query failed (falling back to memory): {e}")
            await self._load()
            keyword = (q or "").strip().lower()
            skills = [
                s for s in self._cache.values()
                if not keyword or keyword in s.name.lower()
                or keyword in (s.description or "").lower()
                or keyword in (s.category or "").lower()
            ]
            skills.sort(key=lambda s: s.name)
            start = (page - 1) * page_size
            return skills[start:start + page_size], len(skills)

    async def refresh(self) -> None:
        """刷新记录状态
        """
        await self._load()
        logger.info(f"DB skill cache refreshed, {len(self._cache)} system skills total")

    def stat_fingerprint(self) -> str:
        """当前缓存指纹(同步): TTL 到期时返回带时间桶的 stale 标记,

        提示词缓存据此调度异步重建(重建会触发 DB 重载), 使多副本下的
        技能索引在 TTL 窗口内主动收敛, 不依赖工具调用触发 get_all。
        """
        if self._loaded_at == 0.0 or time.monotonic() - self._loaded_at >= self._ttl_seconds:
            bucket = int(time.monotonic() // max(1.0, self._ttl_seconds))
            return f"{self._fingerprint}:stale:{bucket}"
        return f"{self._fingerprint}:g{self._generation}"

    async def _ensure_fresh(self) -> None:
        if not self._cache and self._loaded_at == 0.0:
            await self._load()
            return
        if time.monotonic() - self._loaded_at >= self._ttl_seconds:
            await self._load()

    async def _load(self) -> None:
        try:
            async with self._session_factory() as session:
                rows = (await session.execute(
                    select(SkillModel).where(
                        SkillModel.scope.in_((SKILL_SCOPE_SYSTEM, SKILL_SCOPE_PUBLIC)),
                        SkillModel.status == SKILL_STATUS_PUBLISHED,
                        SkillModel.review_status == SKILL_REVIEW_APPROVED,
                    )
                )).scalars().all()
                version_ids = [r.current_version_id for r in rows if r.current_version_id]
                versions = {}
                if version_ids:
                    vrows = (await session.execute(
                        select(SkillVersionModel).where(SkillVersionModel.id.in_(version_ids))
                    )).scalars().all()
                    versions = {v.id: v for v in vrows}
                assets: Dict[str, List[str]] = {}
                if version_ids:
                    arows = (await session.execute(
                        select(SkillAssetModel.skill_id, SkillAssetModel.relative_path)
                        .where(SkillAssetModel.version_id.in_(version_ids))
                    )).all()
                    for a in arows:
                        assets.setdefault(a.skill_id, []).append(a.relative_path)

                cache: Dict[str, Skill] = {}
                for row in rows:
                    cache[row.name] = self._build_skill(row, versions.get(row.current_version_id), assets.get(row.id, []))
                self._cache = cache
                self._loaded_at = time.monotonic()
                self._fingerprint = self._compute_fingerprint(cache)
        except Exception as e:
            # 读路径降级: 保留旧缓存, 不给会话主链路抛错
            logger.warning(f"Failed to load DB skills (keeping old cache): {e}")

    def _compute_fingerprint(self, cache: Dict[str, Skill]) -> str:
        items = sorted(
            (name, s.skill_id, s.version_id, s.enabled, len(s.asset_paths))
            for name, s in cache.items()
        )
        return f"{zlib.crc32(repr(items).encode()):x}:{len(items)}"

    @staticmethod
    def _build_skill(row: SkillModel, version: Optional[SkillVersionModel], asset_paths: List[str]) -> Skill:
        metadata = dict(row.metadata_json or {})
        dependency = _parse_dependency(metadata.get("dependency"))
        metadata_obj = _parse_metadata(metadata.get("metadata") if isinstance(metadata.get("metadata"), dict) else metadata)
        requires = _parse_requires(metadata)
        enabled = bool(row.enabled)
        gating_reason = ""
        if enabled and requires:
            bin_hint, env_reason = _check_requires(requires)
            if env_reason:
                enabled = False
                gating_reason = f"{bin_hint}; {env_reason}" if bin_hint else env_reason
            elif bin_hint:
                gating_reason = f"依赖提示(以执行环境实测为准): {bin_hint}"
        return Skill(
            name=row.name,
            skill_id=row.id,
            version_id=row.current_version_id or "",
            version=str(metadata.get("version") or (metadata_obj.version if metadata_obj else None) or row.current_version_no or "1.0.0"),
            description=row.description or "",
            keywords=list(row.keywords or []) or None,
            file_extensions=list(row.file_extensions or []),
            enabled=enabled,
            path="",
            asset_paths=sorted(asset_paths),
            dependency=dependency,
            requires=requires,
            permissions=metadata.get("permissions"),
            content=(version.body or "") if version else "",
            category=row.category or metadata.get("category") or (metadata_obj.category if metadata_obj else None),
            metadata=metadata_obj,
            gating_reason=gating_reason,
        )

    # ── 管理端写入 ────────────────────────────────────────

    async def write_enabled(self, name: str, enabled: bool) -> bool:
        """写入启用状态

        Args:
            name: 名称
            enabled: 是否启用
        """
        try:
            async with self._session_factory() as session:
                result = await session.execute(
                    update(SkillModel)
                    .where(
                        SkillModel.name == name,
                        SkillModel.owner_user_id == "",
                        SkillModel.status == SKILL_STATUS_PUBLISHED,
                    )
                    .values(enabled=enabled)
                )
                await session.commit()
                if not result.rowcount:
                    return False
            self._bump()
            return True
        except Exception as e:
            logger.error(f"Failed to toggle DB skill [{name}]: {e}")
            return False

    async def write_content(self, name: str, content: str) -> bool:
        """写入内容

        Args:
            name: 名称
            content: 内容
        """
        try:
            async with self._session_factory() as session:
                row = (await session.execute(
                    select(SkillModel).where(
                        SkillModel.name == name,
                        SkillModel.owner_user_id == "",
                        SkillModel.status == SKILL_STATUS_PUBLISHED,
                    ).limit(1)
                )).scalar_one_or_none()
                if row is None:
                    return False
                current = await session.get(SkillVersionModel, row.current_version_id) if row.current_version_id else None
                metadata = dict(current.metadata_json or {}) if current else {"name": name}
                metadata["name"] = name
                raw = compose_skill_markdown(
                    name=name,
                    description=str(metadata.get("description") or row.description or ""),
                    body=content.strip(),
                    extra={k: v for k, v in metadata.items() if k not in ("name", "description")},
                )
                version = SkillVersion(
                    id="", skill_id=row.id, version_no=0,
                    content=raw, body=content.strip(), metadata=metadata,
                    author_user_id="", change_note="管理端在线编辑", review_status="approved",
                )
                from app.infrastructure.persistence.skills.repositories.db_skill_catalog_repository import (
                    DBSkillCatalogRepository,
                )
                catalog = DBSkillCatalogRepository(session)
                current_assets = await catalog.list_assets(row.id)
                await catalog.create_version(
                    row.id, version,
                    assets=[
                        type(a)(
                            id="", skill_id=row.id, version_id="",
                            relative_path=a.relative_path, media_type=a.media_type,
                            content_hash=a.content_hash, content=a.content,
                            content_encoding=a.content_encoding,
                            storage_url=a.storage_url, size_bytes=a.size_bytes,
                        )
                        for a in current_assets
                    ],
                    change_note="管理端在线编辑", publish=True,
                )
                await session.commit()
            self._bump()
            return True
        except Exception as e:
            logger.error(f"Failed to edit DB skill [{name}] content: {e}")
            return False

    async def read_asset(self, name: str, relative_path: str) -> Optional[bytes]:
        """读取资产内容

        Args:
            name: 名称
            relative_path: 参数
        """
        try:
            async with self._session_factory() as session:
                row = (await session.execute(
                    select(SkillModel).where(
                        SkillModel.name == name,
                        SkillModel.owner_user_id == "",
                        SkillModel.status == SKILL_STATUS_PUBLISHED,
                    ).limit(1)
                )).scalar_one_or_none()
                if row is None or not row.current_version_id:
                    return None
                asset = (await session.execute(
                    select(SkillAssetModel).where(
                        SkillAssetModel.skill_id == row.id,
                        SkillAssetModel.version_id == row.current_version_id,
                        SkillAssetModel.relative_path == relative_path,
                    ).limit(1)
                )).scalar_one_or_none()
                if asset is None:
                    return None
                if asset.content_encoding == "base64":
                    return base64.b64decode(asset.content or "")
                return (asset.content or "").encode("utf-8")
        except Exception as e:
            logger.warning(f"Failed to read skill asset [{name}/{relative_path}]: {e}")
            return None

    def _bump(self) -> None:
        """本副本写操作后立即失效缓存(跨副本由TTL收敛)"""
        self._generation += 1
        self._loaded_at = 0.0
        self._cache = {}
