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

"""技能中心应用服务 - 列表/详情/版本/安装/收藏/创建/编辑/归档/上传/对话提炼

分层约定:
- 权限与业务规则在服务层; 统一存储细节在 SkillCatalogRepository
- 编辑新增版本, 回滚同样新增版本, 历史不可覆盖
- 个人技能仅属主可改; 系统技能治理限管理员
- 读路径异常降级, 写路径返回明确原因
"""
import asyncio
import hashlib
import json
import logging
import re
from datetime import datetime
from typing import Iterable, List, Optional, Tuple

from app.core.features import is_reply_language_enabled
from app.domain.ports.llm.llm import LLM
from app.domain.agents.language import resolve_working_language
from app.domain.agents.prompts.registry.packs import localize_assistive_prompt
from app.domain.skills.models.skill_catalog import (
    SKILL_REVIEW_APPROVED,
    SKILL_REVIEW_PENDING,
    SKILL_REVIEW_REJECTED,
    SKILL_SCOPE_PERSONAL,
    SKILL_SCOPE_PUBLIC,
    SKILL_SCOPE_SYSTEM,
    SKILL_SOURCE_CONVERSATION,
    SKILL_SOURCE_IMPORTED,
    SKILL_SOURCE_USER_CREATED,
    SKILL_STATUS_ARCHIVED,
    SKILL_STATUS_DRAFT,
    SKILL_STATUS_PUBLISHED,
    SkillAsset,
    SkillListEntry,
    SkillPackageParseResult,
    SkillRecord,
    SkillStats,
    SkillUserState,
    SkillVersion,
)
from app.domain.ports.storage.uow import IUnitOfWork
from app.domain.skills.authoring.package_parser import (
    build_parse_result,
    compose_skill_markdown,
    decode_asset_bytes,
    guess_media_type,
    sha256_hex,
)
from app.domain.skills.authoring.spec_validator import validate_skill_spec
from app.core.config import get_settings

logger = logging.getLogger(__name__)

_MAX_BODY_CHARS = 32_000
_PUBLIC_SCOPES = (SKILL_SCOPE_SYSTEM, SKILL_SCOPE_PUBLIC)
# 对话提炼: 回答下限(内容不足不提炼)/送审截断(控制成本)/LLM硬超时(秒)
_MIN_ANSWER_CHARS = 40
_MAX_ANSWER_CHARS = 8_000
_MAX_QUESTION_CHARS = 2_000
_EXTRACTION_TIMEOUT_SECONDS = 20
# 送审文本控制字符清洗(保留\n\t)——会话消息可能残留历史工具输出字符,
# 直接进LLM请求体会破坏JSON序列化(与routine_service同因)
_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")


class SkillAccessError(Exception):
    """技能不存在或无权访问"""


class SkillForbiddenError(SkillAccessError):
    """技能存在但当前用户无权执行该操作（接口层映射为 403）"""


class _DraftInsufficientError(Exception):
    """LLM判定回答不足以形成可复用技能(非故障, 不再逐档重试/降级)"""


class SkillCatalogService:
    """统一技能中心服务"""

    def __init__(
            self, uow_factory, skill_service=None,
            llm: Optional[LLM] = None, fallback_llms: Optional[List[LLM]] = None,
    ):
        """构造函数

        Args:
            uow_factory: 工作单元工厂
            skill_service: 运行时技能服务(可选)
            llm: 对话提炼首选LLM(轻量档, 由DI解析);None时降级原文模板草稿
            fallback_llms: 逐档升级回退链(planner→main, 同配置已在DI层去重)
        """
        self._uow_factory = uow_factory
        self._skill_service = skill_service
        self._llm_chain = [x for x in [llm, *(fallback_llms or [])] if x is not None]

    # ── 权限 ──────────────────────────────────────────────
    @staticmethod
    def can_view(skill: SkillRecord, user_id: str, is_admin: bool = False) -> bool:
        """判断是否可以查看

        Args:
            skill: 技能
            user_id: 用户 ID
            is_admin: 是否管理员
        """
        if is_admin:
            return True
        if skill.owner_user_id == user_id:
            return True
        if skill.scope in _PUBLIC_SCOPES:
            # D3: 公开技能必须审核通过才对他人可见; 系统技能沿用既有规则
            if skill.scope == SKILL_SCOPE_PUBLIC:
                return (
                    skill.review_status == SKILL_REVIEW_APPROVED
                    and skill.status != SKILL_STATUS_DRAFT
                )
            return skill.status != SKILL_STATUS_DRAFT
        return False

    @staticmethod
    def can_manage(skill: SkillRecord, user_id: str, is_admin: bool = False) -> bool:
        # D5: 系统技能治理限管理员；个人/公开技能仅属主可改，
        # 管理员不再代改他人 personal 技能正文。
        """判断是否可以manage

        Args:
            skill: 技能
            user_id: 用户 ID
            is_admin: 是否管理员
        """
        if skill.scope == SKILL_SCOPE_SYSTEM:
            return bool(is_admin)
        return bool(user_id) and skill.owner_user_id == user_id

    @staticmethod
    def can_archive(skill: SkillRecord, user_id: str, is_admin: bool = False) -> bool:
        """归档/下架治理：属主，或管理员对任意技能执行

        Args:
            skill: 技能
            user_id: 用户 ID
            is_admin: 是否管理员
        """
        if is_admin:
            return True
        return SkillCatalogService.can_manage(skill, user_id)

    async def _get_visible(
            self, uow: IUnitOfWork, skill_id: str, user_id: str, is_admin: bool,
            include_content: bool = True,
    ) -> SkillRecord:
        skill = await uow.skill_catalog.get_skill(skill_id, include_content=include_content)
        if skill is None or skill.status == SKILL_STATUS_ARCHIVED:
            raise SkillAccessError("The skill does not exist or has been archived")
        if not self.can_view(skill, user_id, is_admin):
            raise SkillAccessError(
                "You cannot access this skill: it may be someone's personal skill or has not passed public review; to use it, ask the owner to submit it for public review or contact an administrator"
            )
        return skill

    # ── 查询 ──────────────────────────────────────────────
    async def list_skills(
            self,
            user_id: str,
            is_admin: bool = False,
            *,
            q: str = "",
            scope: str = "",
            source_type: str = "",
            category: str = "",
            tag: str = "",
            status: str = "",
            sort: str = "updated",
            include_disabled: bool = True,
            owner_user_id: str = "",
            page: int = 1,
            page_size: int = 20,
    ) -> Tuple[List[SkillListEntry], int]:
        """列出技能

        Args:
            user_id: 用户 ID
            is_admin: 是否管理员
            q: 查询关键词
            scope: 范围
            source_type: 来源类型
            category: 分类
            tag: 标签
            status: 状态
            sort: 排序方式
            include_disabled: 是否包含已禁用
            owner_user_id: 所有者用户 ID
            page: 页码
            page_size: 每页数量
        """
        async with self._uow_factory() as uow:
            records, total = await uow.skill_catalog.list_skills(
                viewer_user_id=user_id, is_admin=is_admin, q=q,
                scope=scope, source_type=source_type, category=category, tag=tag,
                status=status, sort=sort, include_disabled=include_disabled,
                owner_user_id=owner_user_id,
                page=page, page_size=page_size,
            )
            ids = [r.id for r in records]
            stats = await uow.skill_catalog.get_stats(ids)
            states = {s.skill_id: s for s in await uow.skill_catalog.list_states(user_id)}
        return [
            SkillListEntry(skill=r, stats=stats.get(r.id, SkillStats()), state=states.get(r.id))
            for r in records
        ], total

    async def get_detail(self, user_id: str, skill_id: str, is_admin: bool = False) -> SkillRecord:
        """获取详情

        Args:
            user_id: 用户 ID
            skill_id: 技能 ID
            is_admin: 是否管理员
        """
        async with self._uow_factory() as uow:
            return await self._get_visible(uow, skill_id, user_id, is_admin)

    async def list_versions(self, user_id: str, skill_id: str, is_admin: bool = False) -> List[SkillVersion]:
        """列出版本

        Args:
            user_id: 用户 ID
            skill_id: 技能 ID
            is_admin: 是否管理员
        """
        async with self._uow_factory() as uow:
            await self._get_visible(uow, skill_id, user_id, is_admin, include_content=False)
            return await uow.skill_catalog.list_versions(skill_id)

    async def get_version(self, user_id: str, skill_id: str, version_id: str,
                          is_admin: bool = False) -> SkillVersion:
        """获取版本

        Args:
            user_id: 用户 ID
            skill_id: 技能 ID
            version_id: 版本 ID
            is_admin: 是否管理员
        """
        async with self._uow_factory() as uow:
            await self._get_visible(uow, skill_id, user_id, is_admin, include_content=False)
            version = await uow.skill_catalog.get_version(version_id)
        if version is None or version.skill_id != skill_id:
            raise SkillAccessError("Version not found")
        return version

    async def list_assets(self, user_id: str, skill_id: str, is_admin: bool = False,
                          version_id: Optional[str] = None) -> List[SkillAsset]:
        """列出资产

        Args:
            user_id: 用户 ID
            skill_id: 技能 ID
            is_admin: 是否管理员
            version_id: 版本 ID
        """
        async with self._uow_factory() as uow:
            await self._get_visible(uow, skill_id, user_id, is_admin, include_content=False)
            assets = await uow.skill_catalog.list_asset_meta(skill_id, version_id)
        return assets

    async def list_mine(self, user_id: str, kind: str, limit: int = 200) -> List[SkillRecord]:
        """列出我的

        Args:
            user_id: 用户 ID
            kind: 类别
            limit: 数量上限
        """
        async with self._uow_factory() as uow:
            if kind == "created":
                return await uow.skill_catalog.list_by_owner(user_id, include_content=False, limit=limit)
            if kind == "installed":
                return await uow.skill_catalog.list_installed(user_id, limit=limit)
            if kind == "favorites":
                return await uow.skill_catalog.list_favorites(user_id, limit=limit)
        return []

    async def list_mine_entries(
            self, user_id: str, kind: str, page: int = 1, page_size: int = 20, q: str = "",
    ) -> Tuple[List[SkillListEntry], int]:
        """我的技能列表(真分页, 含统计与用户状态)

        Args:
            user_id: 用户 ID
            kind: 类别
            page: 页码
            page_size: 每页数量
            q: 查询关键词
        """
        async with self._uow_factory() as uow:
            if kind == "created":
                # 按属主而非 scope 过滤: 已提交公开审核的技能仍需在"我创建的"里可见
                records, total = await uow.skill_catalog.list_skills(
                    viewer_user_id=user_id,
                    is_admin=False,
                    owner_user_id=user_id,
                    q=q,
                    page=page,
                    page_size=page_size,
                )
            elif kind == "installed":
                records, total = await uow.skill_catalog.list_installed_paged(
                    user_id, page=page, page_size=page_size, q=q,
                )
            elif kind == "favorites":
                records, total = await uow.skill_catalog.list_favorites_paged(
                    user_id, page=page, page_size=page_size, q=q,
                )
            else:
                records, total = [], 0
            ids = [r.id for r in records]
            stats = await uow.skill_catalog.get_stats(ids)
            states = {s.skill_id: s for s in await uow.skill_catalog.list_states(user_id)}
        return [
            SkillListEntry(skill=r, stats=stats.get(r.id, SkillStats()), state=states.get(r.id))
            for r in records
        ], total

    async def get_stats(self, user_id: str, skill_id: str, is_admin: bool = False) -> SkillStats:
        """获取统计

        Args:
            user_id: 用户 ID
            skill_id: 技能 ID
            is_admin: 是否管理员
        """
        async with self._uow_factory() as uow:
            await self._get_visible(uow, skill_id, user_id, is_admin, include_content=False)
            stats = await uow.skill_catalog.get_stats([skill_id])
        return stats.get(skill_id, SkillStats())

    # ── 创建/编辑/归档 ────────────────────────────────────
    async def create_personal(
            self,
            user_id: str,
            *,
            name: str,
            description: str,
            content: str,
            category: str = "",
            tags: Optional[List[str]] = None,
            keywords: Optional[List[str]] = None,
            file_extensions: Optional[List[str]] = None,
            source_type: str = SKILL_SOURCE_USER_CREATED,
            source_session_id: str = "",
            source_message_id: str = "",
            assets: Optional[List[SkillAsset]] = None,
            status: str = SKILL_STATUS_PUBLISHED,
            metadata: Optional[dict] = None,
            raw_content: str = "",
    ) -> SkillRecord:
        """创建个人数据

        Args:
            user_id: 用户 ID
            name: 名称
            description: 描述
            content: 内容
            category: 分类
            tags: 标签集合
            keywords: 关键词集合
            file_extensions: 文件扩展名集合
            source_type: 来源类型
            source_session_id: 来源会话 ID
            source_message_id: 来源消息 ID
            assets: 资产列表
            status: 状态
            metadata: 元数据
            raw_content: 原始内容
        """
        name = (name or "").strip()
        description = (description or "").strip()
        content = (content or "").strip()[:_MAX_BODY_CHARS]
        violations = validate_skill_spec(name, description)
        if not violations.is_valid:
            raise ValueError(f"技能规范不合规: {'; '.join(violations.issues)}")
        if not content:
            raise ValueError("技能正文不能为空")

        meta = dict(metadata or {})
        meta.update({
            "name": name,
            "description": description,
            "category": category or meta.get("category") or "",
            "tags": tags or meta.get("tags") or [],
            "keywords": keywords or meta.get("keywords") or [],
            "file_extensions": file_extensions or meta.get("file_extensions") or [],
        })
        raw = raw_content or compose_skill_markdown(
            name=name, description=description, body=content, extra={
                k: v for k, v in meta.items() if k not in ("name", "description")
            },
        )
        digest = sha256_hex(raw.encode("utf-8"))

        async with self._uow_factory() as uow:
            existing = await uow.skill_catalog.get_by_name(
                name, owner_user_id=user_id, include_content=True, include_archived=True,
            )
            if existing is not None and existing.status != SKILL_STATUS_ARCHIVED:
                raise ValueError(f"技能名已存在: {name}")
            if existing is not None:
                # 同名技能已归档: 软删除记录仍占用唯一名称, 直接恢复并追加版本(历史版本保留)
                await uow.skill_catalog.create_version(
                    existing.id,
                    SkillVersion(
                        id="", skill_id=existing.id, version_no=0,
                        content=raw, body=content, metadata=meta,
                        content_hash=digest, author_user_id=user_id, change_note="恢复归档技能",
                    ),
                    assets=assets or [],
                )
                created = await uow.skill_catalog.update_skill_fields(
                    existing.id,
                    description=description,
                    category=meta.get("category") or "",
                    tags=meta.get("tags") or [],
                    keywords=meta.get("keywords") or [],
                    file_extensions=meta.get("file_extensions") or [],
                    status=status,
                    visibility="private",
                    enabled=True,
                    # 新内容未经审核: 统一恢复为个人技能, 公开需属主重新提交审核
                    scope=SKILL_SCOPE_PERSONAL,
                    review_status=SKILL_REVIEW_APPROVED,
                    review_reason="",
                    source_type=source_type,
                    source_session_id=source_session_id or "",
                    source_message_id=source_message_id or "",
                )
            else:
                await self._ensure_personal_quota(uow, user_id)
                record = SkillRecord(
                    id="", name=name, description=description,
                    category=meta.get("category") or "",
                    tags=meta.get("tags") or [],
                    keywords=meta.get("keywords") or [],
                    file_extensions=meta.get("file_extensions") or [],
                    scope=SKILL_SCOPE_PERSONAL,
                    source_type=source_type,
                    status=status,
                    visibility="private",
                    owner_user_id=user_id,
                    enabled=True,
                    metadata=meta,
                    requires=dict(meta.get("requires") or {}),
                    dependency=dict(meta.get("dependency") or {}),
                    source_session_id=source_session_id or "",
                    source_message_id=source_message_id or "",
                )
                created = await uow.skill_catalog.create_skill(record, SkillVersion(
                    id="", skill_id="", version_no=1,
                    content=raw, body=content, metadata=meta,
                    content_hash=digest, author_user_id=user_id, change_note="创建技能",
                ), assets=assets or [])
            # 个人自建技能默认视为已安装(可用), 不涉及下载语义
            await uow.skill_catalog.set_state(user_id, created.id, installed=True, enabled=True)
        await self._refresh_runtime()
        return created

    async def update_personal(
            self,
            user_id: str,
            skill_id: str,
            *,
            description: Optional[str] = None,
            content: Optional[str] = None,
            category: Optional[str] = None,
            keywords: Optional[List[str]] = None,
            file_extensions: Optional[List[str]] = None,
            change_note: str = "编辑技能",
            is_admin: bool = False,
    ) -> SkillRecord:
        """更新个人数据

        Args:
            user_id: 用户 ID
            skill_id: 技能 ID
            description: 描述
            content: 内容
            category: 分类
            keywords: 关键词集合
            file_extensions: 文件扩展名集合
            change_note: 变更说明
            is_admin: 是否管理员
        """
        async with self._uow_factory() as uow:
            skill = await self._get_visible(uow, skill_id, user_id, is_admin)
            if not self.can_manage(skill, user_id, is_admin):
                raise SkillForbiddenError(
                    "You cannot modify this skill: only the skill owner can; for collaboration or handover, contact a super administrator to transfer ownership"
                )
            new_description = (description if description is not None else skill.description).strip()
            new_body = (content if content is not None else skill.content).strip()[:_MAX_BODY_CHARS]
            if not new_body:
                raise ValueError("技能正文不能为空")
            violations = validate_skill_spec(skill.name, new_description)
            if not violations.is_valid:
                raise ValueError(f"技能规范不合规: {'; '.join(violations.issues)}")
            meta = dict(skill.metadata or {})
            meta.update({"name": skill.name, "description": new_description})
            if category is not None:
                meta["category"] = category
            if keywords is not None:
                meta["keywords"] = keywords
            if file_extensions is not None:
                meta["file_extensions"] = file_extensions
            raw = compose_skill_markdown(
                name=skill.name, description=new_description, body=new_body,
                extra={k: v for k, v in meta.items() if k not in ("name", "description")},
            )
            # 编辑正文不丢失当前版本资源: 资源复制到新版本
            current_assets = await uow.skill_catalog.list_assets(skill_id)
            await uow.skill_catalog.create_version(
                skill_id,
                SkillVersion(
                    id="", skill_id=skill_id, version_no=0,
                    content=raw, body=new_body, metadata=meta,
                    content_hash=sha256_hex(raw.encode("utf-8")),
                    author_user_id=user_id, change_note=change_note,
                ),
                assets=[
                    SkillAsset(
                        id="", skill_id=skill_id, version_id="",
                        relative_path=a.relative_path, media_type=a.media_type,
                        content_hash=a.content_hash, content=a.content,
                        content_encoding=a.content_encoding,
                        storage_url=a.storage_url, size_bytes=a.size_bytes,
                    )
                    for a in current_assets
                ],
                change_note=change_note, author_user_id=user_id,
            )
            fields = {"description": new_description}
            if category is not None:
                fields["category"] = category
            if keywords is not None:
                fields["keywords"] = keywords
            if file_extensions is not None:
                fields["file_extensions"] = file_extensions
            updated = await uow.skill_catalog.update_skill_fields(skill_id, **fields)
        await self._refresh_runtime()
        return updated

    async def rollback(self, user_id: str, skill_id: str, version_id: str,
                       is_admin: bool = False) -> SkillVersion:
        """回滚: 以历史版本内容新增版本, 不覆盖历史

        Args:
            user_id: 用户 ID
            skill_id: 技能 ID
            version_id: 版本 ID
            is_admin: 是否管理员
        """
        async with self._uow_factory() as uow:
            skill = await self._get_visible(uow, skill_id, user_id, is_admin)
            if not self.can_manage(skill, user_id, is_admin):
                raise SkillForbiddenError(
                    "You cannot roll back this skill: only the skill owner can roll back versions; ask the owner for old version content"
                )
            old = await uow.skill_catalog.get_version(version_id)
            if old is None or old.skill_id != skill_id:
                raise SkillAccessError("Version not found")
            old_assets = await uow.skill_catalog.list_assets(skill_id, version_id)
            version = await uow.skill_catalog.create_version(
                skill_id,
                SkillVersion(
                    id="", skill_id=skill_id, version_no=0,
                    content=old.content, body=old.body, metadata=old.metadata,
                    content_hash=old.content_hash, author_user_id=user_id,
                    change_note=f"回滚到版本 v{old.version_no}",
                ),
                assets=[
                    SkillAsset(
                        id="", skill_id=skill_id, version_id="",
                        relative_path=a.relative_path, media_type=a.media_type,
                        content_hash=a.content_hash, content=a.content,
                        content_encoding=a.content_encoding,
                        storage_url=a.storage_url, size_bytes=a.size_bytes,
                    )
                    for a in old_assets
                ],
                change_note=f"回滚到版本 v{old.version_no}",
                author_user_id=user_id,
            )
            # 同步目录投影，空列表表示该版本明确没有关键词或文件类型。
            old_meta = old.metadata or {}
            fields = {}
            if old_meta.get("description"):
                fields["description"] = str(old_meta["description"])
            if old_meta.get("category"):
                fields["category"] = str(old_meta["category"])[:64]
            for key in ("keywords", "file_extensions"):
                if isinstance(old_meta.get(key), list):
                    fields[key] = old_meta[key]
            if fields:
                await uow.skill_catalog.update_skill_fields(skill_id, **fields)
        await self._refresh_runtime()
        return version

    async def archive(self, user_id: str, skill_id: str, is_admin: bool = False) -> bool:
        """归档技能

        Args:
            user_id: 用户 ID
            skill_id: 技能 ID
            is_admin: 是否管理员
        """
        async with self._uow_factory() as uow:
            skill = await self._get_visible(uow, skill_id, user_id, is_admin, include_content=False)
            if not self.can_archive(skill, user_id, is_admin):
                raise SkillForbiddenError(
                    "You cannot delete this skill: only the skill owner can; administrators can archive it in the admin skill management page"
                )
            archived = await uow.skill_catalog.archive_skill(skill_id)
        await self._refresh_runtime()
        return archived

    async def set_enabled(self, user_id: str, skill_id: str, enabled: bool,
                          is_admin: bool = False) -> SkillRecord:
        """设置启用状态

        Args:
            user_id: 用户 ID
            skill_id: 技能 ID
            enabled: 是否启用
            is_admin: 是否管理员
        """
        async with self._uow_factory() as uow:
            skill = await self._get_visible(uow, skill_id, user_id, is_admin, include_content=False)
            if not self.can_manage(skill, user_id, is_admin):
                raise SkillForbiddenError(
                    "You cannot enable or disable this skill: only the skill owner can; administrators can disable it in the admin page"
                )
            updated = await uow.skill_catalog.update_skill_fields(skill_id, enabled=enabled)
        await self._refresh_runtime()
        return updated

    async def publish(self, user_id: str, skill_id: str, is_admin: bool = False) -> SkillRecord:
        """发布技能(管理端治理): 状态置为published并启用

        Args:
            user_id: 用户 ID
            skill_id: 技能 ID
            is_admin: 是否管理员
        """
        async with self._uow_factory() as uow:
            skill = await self._get_visible(uow, skill_id, user_id, is_admin, include_content=False)
            if not self.can_manage(skill, user_id, is_admin):
                raise SkillForbiddenError(
                    "You cannot publish this skill: only the skill owner can; to make it available to others, ask the owner to submit it for public review"
                )
            updated = await uow.skill_catalog.update_skill_fields(
                skill_id, status=SKILL_STATUS_PUBLISHED, enabled=True,
            )
        await self._refresh_runtime()
        return updated

    @staticmethod
    async def _ensure_personal_quota(uow: IUnitOfWork, user_id: str) -> None:
        """个人技能数量配额: 与自建 MCP/A2A 同口径(默认 5 个), 归档不占额"""
        limit = int(get_settings().user_max_personal_skills)
        if limit <= 0:
            return
        count = await uow.skill_catalog.count_personal_by_owner(
            user_id, include_archived=False,
        )
        if count >= limit:
            raise ValueError(
                f"个人技能数量已达上限({limit}个)，当前已有 {count} 个。"
                "请先归档不再使用的技能后再创建；如需更高配额请联系管理员"
            )

    # ── D3 审核状态机: 提交 → 待审 → 通过/驳回 ─────────────
    async def submit_for_review(self, user_id: str, skill_id: str) -> SkillRecord:
        """属主提交 personal 技能转公开审核: scope→public + review_status→pending

        审核未通过前，该技能仅属主可见（list/can_view 均按 review_status 过滤）。

        Args:
            user_id: 用户 ID
            skill_id: 技能 ID
        """
        async with self._uow_factory() as uow:
            skill = await self._get_visible(uow, skill_id, user_id, False)
            if skill.owner_user_id != user_id:
                raise SkillForbiddenError("Only the skill owner can submit it for review")
            if skill.review_status == SKILL_REVIEW_PENDING:
                raise ValueError("该技能已在审核中，请等待管理员处理")
            if skill.scope != SKILL_SCOPE_PERSONAL:
                raise ValueError("仅个人技能可提交公开审核")
            updated = await uow.skill_catalog.update_skill_fields(
                skill_id,
                scope=SKILL_SCOPE_PUBLIC,
                visibility="public",
                review_status=SKILL_REVIEW_PENDING,
                review_reason="",
                reviewed_by="",
                reviewed_at=None,
                submitted_at=datetime.now(),
            )
        await self._refresh_runtime()
        return updated

    async def review(
            self, admin_id: str, skill_id: str, approve: bool, reason: str = "",
    ) -> SkillRecord:
        """管理员审核: 通过后公开可见并发布; 驳回记录原因并回退为个人技能

        Args:
            admin_id: 管理员 ID
            skill_id: 技能 ID
            approve: 是否批准
            reason: 原因
        """
        reason = (reason or "").strip()[:500]
        if not approve and not reason:
            raise ValueError("驳回必须填写原因，便于作者修改")
        async with self._uow_factory() as uow:
            skill = await uow.skill_catalog.get_skill(skill_id, include_content=False)
            if skill is None or skill.status == SKILL_STATUS_ARCHIVED:
                raise SkillAccessError("The skill does not exist or has been archived")
            if skill.review_status != SKILL_REVIEW_PENDING:
                raise ValueError("该技能不在待审状态，无法审核")
            now = datetime.now()
            if approve:
                fields = dict(
                    review_status=SKILL_REVIEW_APPROVED,
                    review_reason=reason,
                    reviewed_by=admin_id,
                    reviewed_at=now,
                    scope=SKILL_SCOPE_PUBLIC,
                    visibility="public",
                    status=SKILL_STATUS_PUBLISHED,
                    enabled=True,
                )
                # 审核结果同步到当前版本, 保持版本历史可追溯
                if skill.current_version_id:
                    await uow.skill_catalog.set_version_review_status(
                        skill.current_version_id, SKILL_REVIEW_APPROVED,
                    )
            else:
                fields = dict(
                    review_status=SKILL_REVIEW_REJECTED,
                    review_reason=reason,
                    reviewed_by=admin_id,
                    reviewed_at=now,
                    scope=SKILL_SCOPE_PERSONAL,
                    visibility="private",
                )
                if skill.current_version_id:
                    await uow.skill_catalog.set_version_review_status(
                        skill.current_version_id, SKILL_REVIEW_REJECTED,
                    )
            updated = await uow.skill_catalog.update_skill_fields(skill_id, **fields)
        await self._refresh_runtime()
        logger.info(
            "admin_audit action=review_skill operator=%s skill=%s owner=%s result=%s reason=%s",
            admin_id, skill_id, skill.owner_user_id,
            "approved" if approve else "rejected", reason,
        )
        return updated

    async def list_reviews(
            self, review_status: str = SKILL_REVIEW_PENDING,
            page: int = 1, page_size: int = 20,
    ) -> Tuple[List[SkillRecord], int]:
        """管理端审核队列(默认待审)

        Args:
            review_status: 审核状态
            page: 页码
            page_size: 每页数量
        """
        async with self._uow_factory() as uow:
            return await uow.skill_catalog.list_reviews(review_status, page, page_size)

    # ── 安装/收藏 ─────────────────────────────────────────
    async def set_installed(self, user_id: str, skill_id: str, installed: bool) -> SkillUserState:
        """设置已安装项

        Args:
            user_id: 用户 ID
            skill_id: 技能 ID
            installed: 已安装状态
        """
        async with self._uow_factory() as uow:
            skill = await self._get_visible(uow, skill_id, user_id, False, include_content=False)
            if installed and skill.status != SKILL_STATUS_PUBLISHED:
                raise ValueError("仅已发布技能可安装")
            state = await uow.skill_catalog.set_state(user_id, skill_id, installed=installed)
        return state

    async def set_favorite(self, user_id: str, skill_id: str, favorite: bool) -> SkillUserState:
        """设置收藏

        Args:
            user_id: 用户 ID
            skill_id: 技能 ID
            favorite: 收藏状态
        """
        async with self._uow_factory() as uow:
            await self._get_visible(uow, skill_id, user_id, False, include_content=False)
            state = await uow.skill_catalog.set_state(user_id, skill_id, favorite=favorite)
        return state

    # ── 技能包上传 ────────────────────────────────────────
    @staticmethod
    def parse_package(markdown: str, files: Iterable[Tuple[str, bytes]]) -> SkillPackageParseResult:
        """解析技能包并返回校验结果(不落库, 不执行脚本)

        Args:
            markdown: Markdown
            files: 文件列表
        """
        return build_parse_result(markdown, files)

    async def save_package(
            self,
            user_id: str,
            parse_result: SkillPackageParseResult,
            files: Iterable[Tuple[str, bytes]],
            *,
            change_note: str = "上传技能包",
    ) -> SkillRecord:
        """保存已通过解析的技能包(仅保存与审核, 不执行脚本)

        Args:
            user_id: 用户 ID
            parse_result: 解析结果
            files: 文件列表
            change_note: 变更说明
        """
        if not parse_result.valid:
            raise ValueError("技能包校验未通过: " + "; ".join(parse_result.errors[:5]))
        assets: List[SkillAsset] = []
        for rel, data in files:
            content, encoding, error = decode_asset_bytes(rel, data)
            if error:
                raise ValueError(error)
            assets.append(SkillAsset(
                id="", skill_id="", version_id="",
                relative_path=rel, media_type=guess_media_type(rel),
                content_hash=sha256_hex(data), content=content,
                content_encoding=encoding, size_bytes=len(data),
            ))
        return await self.create_personal(
            user_id,
            name=parse_result.name,
            description=parse_result.description,
            content=parse_result.body,
            category=parse_result.category,
            tags=parse_result.tags,
            keywords=parse_result.keywords,
            file_extensions=parse_result.file_extensions,
            source_type=SKILL_SOURCE_IMPORTED,
            assets=assets,
            metadata=parse_result.metadata,
            raw_content=parse_result.content,
        )

    # ── 对话提炼(只生成草稿) ──────────────────────────────
    async def extract_draft(
            self, user_id: str, session_id: str, message_id: str = "",
    ) -> dict:
        """从用户拥有的会话回答生成技能草稿(不自动保存)

        提炼走轻量LLM档位链, 输出结构化JSON(名称/描述/正文)后归一校验;
        LLM全档不可用时降级为原文模板草稿(功能不中断); 回答不足以形成
        可复用方法时明确报错, 不硬编步骤。同名个人技能仅提示冲突。

        Args:
            user_id: 用户 ID
            session_id: 会话 ID
            message_id: 消息 ID
        """
        if not session_id:
            raise ValueError("session_id 不能为空")
        session = await self._load_owned_session(user_id, session_id)

        answer, resolved_message_id, question = self._find_assistant_answer(session, message_id)
        if not answer or len(answer.strip()) < _MIN_ANSWER_CHARS:
            raise ValueError("该回答内容不足，暂无法提炼出可复用方法，请选择内容更完整的回答")
        answer = _CONTROL_CHARS.sub("", answer.strip())[:_MAX_ANSWER_CHARS]
        question = _CONTROL_CHARS.sub("", question.strip())[:_MAX_QUESTION_CHARS]
        title = (session.title or "").strip()

        digest = hashlib.md5(
            f"{session_id}:{resolved_message_id}:{answer[:200]}".encode("utf-8")
        ).hexdigest()[:8]
        fallback_name = f"conv-skill-{digest}"
        fallback_description = (
            re.sub(r"[#>*`\n\r\t]+", " ", title or "从对话提炼的可复用方法").strip()
            or "从对话提炼的可复用方法"
        )[:1000]

        warnings: List[str] = []
        try:
            payload = await self._distill_draft(title, question, answer)
        except _DraftInsufficientError as e:
            raise ValueError(f"该回答缺少可复用的操作步骤，暂无法提炼为技能：{e}")
        if payload is None:
            name, description = fallback_name, fallback_description
            body = self._compose_draft_body(title, answer)
            warnings.append("AI 提炼暂不可用，已按回答原文生成草稿，请仔细确认名称、描述与步骤后保存")
        else:
            name = self._normalize_skill_name(payload.get("name"), fallback_name)
            if name == fallback_name:
                warnings.append("AI 建议的技能名不符合命名规范，已改为自动生成的名称，请手动调整")
            raw_description = re.sub(r"\s+", " ", str(payload.get("description") or "")).strip()
            description = self._normalize_description(raw_description, fallback_description)
            if not raw_description:
                warnings.append("AI 未给出技能描述，已使用会话标题，请手动调整")
            elif len(raw_description) > 1000:
                warnings.append("AI 描述超过1000字符已截断，请确认语义完整")
            body = str(payload.get("content") or "").strip()[:_MAX_BODY_CHARS]
            warnings.append("草稿由 AI 从对话整理，请确认名称、描述与步骤后再保存")

        existing = await self._find_same_name_skill(user_id, name)
        if existing is not None:
            warnings.append(
                f"你已拥有同名技能「{name}」，直接保存会因重名失败；"
                f"请改名，或到技能中心编辑该技能（编辑将生成新版本）"
            )

        return {
            "name": name,
            "description": description,
            "content": body,
            "source_session_id": session_id,
            "source_message_id": resolved_message_id,
            "source_type": SKILL_SOURCE_CONVERSATION,
            "warnings": warnings,
        }

    async def assert_session_owned(self, user_id: str, session_id: str) -> None:
        """仅校验会话归属(保存草稿时复用, 避免再次触发LLM提炼)

        Args:
            user_id: 用户 ID
            session_id: 会话 ID
        """
        if not session_id:
            raise ValueError("session_id 不能为空")
        await self._load_owned_session(user_id, session_id)

    async def _load_owned_session(self, user_id: str, session_id: str):
        async with self._uow_factory() as uow:
            session = await uow.session.get_by_id(session_id)
        if session is None:
            raise SkillAccessError("Session not found")
        if session.user_id and session.user_id != user_id:
            raise SkillAccessError("You cannot read this session")
        return session

    async def _find_same_name_skill(self, user_id: str, name: str) -> Optional[SkillRecord]:
        """同名个人技能探测(仅用于草稿告警, 查询异常静默忽略)"""
        try:
            async with self._uow_factory() as uow:
                return await uow.skill_catalog.get_by_name(
                    name, owner_user_id=user_id, include_content=False,
                )
        except Exception as e:
            logger.debug(f"same-name skill probe failed (ignored): {e}")
            return None

    async def _distill_draft(
            self, title: str, question: str, answer: str,
    ) -> Optional[dict]:
        """LLM结构化提炼回答为技能草稿;逐档升级重试,全档失败返回None降级模板"""
        if not self._llm_chain:
            return None
        from app.domain.agents.prompts.fragments import (
            SKILL_EXTRACTION_PROMPT_ZH,
            SKILL_EXTRACTION_PROMPT_EN,
        )
        # 提炼提示词按素材语言选择；开关关闭或中文素材沿用中文母版
        source_text = f"{question or title}\n{answer}"
        language = resolve_working_language(source_text) if is_reply_language_enabled() else None
        template = (
            SKILL_EXTRACTION_PROMPT_ZH
            if language in (None, "zh")
            else SKILL_EXTRACTION_PROMPT_EN
        )
        # replace渲染(非format): 内容含花括号时format会抛错或误替换
        prompt = (
            template
            .replace("{question}", question or f"（会话标题：{title}）")
            .replace("{answer}", answer)
        )
        prompt = localize_assistive_prompt(prompt, source_text)
        last_error: Optional[Exception] = None
        for tier, llm in enumerate(self._llm_chain):
            try:
                response = await asyncio.wait_for(
                    llm.invoke(
                        messages=[{"role": "user", "content": prompt}],
                        tools=None,
                        response_format=None,
                    ),
                    timeout=_EXTRACTION_TIMEOUT_SECONDS,
                )
                raw = str((response or {}).get("content", "") or "")
                return self._parse_draft_payload(raw)
            except _DraftInsufficientError:
                raise
            except Exception as e:
                last_error = e
                logger.warning(f"conversation distillation tier {tier + 1}/{len(self._llm_chain)} failed: {e}")
        logger.warning(f"conversation distillation all tiers failed, degraded to original template: {last_error}")
        return None

    @staticmethod
    def _parse_draft_payload(raw: str) -> dict:
        """解析提炼输出(insufficient/name/description/content);无效抛异常由调用方逐档重试"""
        start, end = raw.find("{"), raw.rfind("}")
        if start < 0 or end <= start:
            raise ValueError("提炼输出无JSON体")
        payload = json.loads(raw[start:end + 1])
        if not isinstance(payload, dict):
            raise ValueError("提炼输出不是JSON对象")
        if payload.get("insufficient"):
            reason = str(payload.get("reason") or "").strip()[:100]
            raise _DraftInsufficientError(reason or "该回答缺少可复用的操作步骤")
        content = str(payload.get("content") or "").strip()
        if len(content) < _MIN_ANSWER_CHARS:
            raise ValueError("提炼正文过短")
        payload["content"] = content
        return payload

    @staticmethod
    def _normalize_skill_name(raw, fallback: str) -> str:
        """归一技能名: 小写/非法字符转连字符/去首尾连字符, 不合规回退自动名"""
        slug = re.sub(r"[^a-z0-9]+", "-", str(raw or "").strip().lower()).strip("-")[:64]
        if not slug or not re.match(r"^[a-z0-9][a-z0-9-]*$", slug):
            return fallback
        return slug

    @staticmethod
    def _normalize_description(raw, fallback: str) -> str:
        """归一描述: 压平空白/截断到索引有效长度60字符"""
        text = re.sub(r"\s+", " ", str(raw or "")).strip()
        return (text or fallback)[:60]

    @staticmethod
    def _find_assistant_answer(session, message_id: str) -> Tuple[str, str, str]:
        """定位目标助手回答及其前一条用户提问(优先ID精确匹配)

        Returns:
            (回答正文, 消息ID, 前一条用户提问; 无则空串)
        """
        events = list(session.events or [])
        candidates = []
        for idx, event in enumerate(events):
            if getattr(event, "type", "") != "message":
                continue
            if getattr(event, "role", "") != "assistant":
                continue
            if getattr(event, "is_thinking", False) or getattr(event, "is_heartbeat", False):
                continue
            text = (getattr(event, "message", "") or "").strip()
            if text:
                candidates.append((idx, getattr(event, "id", ""), text))
        chosen: Optional[Tuple[int, str, str]] = None
        if message_id:
            for item in candidates:
                if item[1] == message_id:
                    chosen = item
                    break
        if chosen is None and candidates:
            chosen = candidates[-1]
        if chosen is None:
            # 回退: 会话最终消息(历史数据可能未保留事件)
            return (session.latest_message or "").strip(), message_id or "", ""
        question = ""
        for idx in range(chosen[0] - 1, -1, -1):
            event = events[idx]
            if getattr(event, "type", "") != "message":
                continue
            if getattr(event, "role", "") != "user":
                continue
            if getattr(event, "is_thinking", False) or getattr(event, "is_heartbeat", False):
                continue
            text = (getattr(event, "message", "") or "").strip()
            if text:
                question = text
                break
        return chosen[2], chosen[1], question

    @staticmethod
    def _compose_draft_body(title: str, answer: str) -> str:
        heading = re.sub(r"\s+", " ", title or "对话提炼技能").strip() or "对话提炼技能"
        excerpt = answer[:8000]
        return (
            f"# {heading}\n\n"
            "## 适用场景\n"
            "当任务与上述标题描述的场景相似时使用本技能。\n\n"
            "## 操作步骤\n"
            f"{excerpt}\n\n"
            "## 注意事项\n"
            "- 本技能由对话内容整理，请人工确认步骤与命令的准确性。\n"
            "- 执行前确认环境依赖与权限；不要把未经审核的脚本直接投入生产。\n"
        )

    # ── 个人技能沉淀/索引/指南(skill_save 工具与对话注入共用) ──
    async def save_skill(
            self,
            user_id: str,
            name: str,
            description: str,
            content: str,
            source_session_id: str = "",
    ) -> tuple:
        """保存个人技能(同名更新为新版本), 返回(是否成功, 提示)

        Args:
            user_id: 用户 ID
            name: 名称
            description: 描述
            content: 内容
            source_session_id: 来源会话 ID
        """
        name = (name or "").strip()
        description = (description or "").strip()
        content = (content or "").strip()[:_MAX_BODY_CHARS]
        violations = validate_skill_spec(name, description)
        if not violations.is_valid:
            return False, f"技能规范不合规: {'; '.join(violations.issues)}"
        if not content:
            return False, "技能正文不能为空"
        try:
            async with self._uow_factory() as uow:
                existing = await uow.skill_catalog.get_by_name(
                    name, owner_user_id=user_id, include_content=True,
                )
                source_type = SKILL_SOURCE_CONVERSATION if source_session_id else SKILL_SOURCE_USER_CREATED
                if existing is not None:
                    meta = dict(existing.metadata or {})
                    meta.update({"name": name, "description": description})
                    raw = compose_skill_markdown(
                        name=name, description=description, body=content,
                        extra={k: v for k, v in meta.items() if k not in ("name", "description")},
                    )
                    await uow.skill_catalog.create_version(
                        existing.id,
                        SkillVersion(
                            id="", skill_id=existing.id, version_no=0,
                            content=raw, body=content, metadata=meta,
                            content_hash=sha256_hex(raw.encode("utf-8")),
                            author_user_id=user_id, change_note="技能沉淀更新",
                        ),
                        assets=[
                            SkillAsset(
                                id="", skill_id=existing.id, version_id="",
                                relative_path=a.relative_path, media_type=a.media_type,
                                content_hash=a.content_hash, content=a.content,
                                content_encoding=a.content_encoding,
                                storage_url=a.storage_url, size_bytes=a.size_bytes,
                            )
                            for a in await uow.skill_catalog.list_assets(existing.id)
                        ],
                        change_note="技能沉淀更新", author_user_id=user_id,
                    )
                    await uow.skill_catalog.update_skill_fields(
                        existing.id,
                        description=description,
                        enabled=True,
                        status=SKILL_STATUS_PUBLISHED,
                        source_type=source_type,
                        source_session_id=source_session_id or existing.source_session_id,
                    )
                    await uow.skill_catalog.set_state(user_id, existing.id, installed=True, enabled=True)
                else:
                    await self._ensure_personal_quota(uow, user_id)
                    raw = compose_skill_markdown(name=name, description=description, body=content)
                    meta = {"name": name, "description": description}
                    created = await uow.skill_catalog.create_skill(
                        SkillRecord(
                            id="", name=name, description=description,
                            scope=SKILL_SCOPE_PERSONAL,
                            source_type=source_type,
                            status=SKILL_STATUS_PUBLISHED,
                            visibility="private",
                            owner_user_id=user_id,
                            enabled=True,
                            source_session_id=source_session_id or "",
                            metadata=meta,
                        ),
                        SkillVersion(
                            id="", skill_id="", version_no=1,
                            content=raw, body=content, metadata=meta,
                            content_hash=sha256_hex(raw.encode("utf-8")),
                            author_user_id=user_id, change_note="技能沉淀创建",
                        ),
                        assets=[],
                    )
                    await uow.skill_catalog.set_state(user_id, created.id, installed=True, enabled=True)
        except Exception as e:
            logger.warning(f"failed to save skill (user[{user_id}], skills[{name}]): {e}")
            return False, f"保存技能失败: {e}"
        await self._refresh_runtime()
        return True, "技能已保存"

    async def build_skill_index(self, user_id: str) -> Optional[str]:
        """构建个人技能索引(渐进披露: 仅 name+description)

        Args:
            user_id: 用户 ID
        """
        try:
            async with self._uow_factory() as uow:
                records = await uow.skill_catalog.list_by_owner(
                    user_id, include_content=False, limit=50,
                )
        except Exception as e:
            logger.warning(f"failed to query skill index (degraded to empty): user={user_id}, error={e}")
            return None
        lines = [f"- {r.name}: {r.description}" for r in records if r.enabled]
        return "\n".join(lines) if lines else None

    async def get_skill_guide(self, user_id: str, name: str) -> Optional[str]:
        """按名加载个人技能指南全文

        Args:
            user_id: 用户 ID
            name: 名称
        """
        try:
            async with self._uow_factory() as uow:
                record = await uow.skill_catalog.get_by_name(
                    (name or "").strip(), owner_user_id=user_id, include_content=True,
                )
            if record is None or not record.enabled or record.status == SKILL_STATUS_ARCHIVED:
                return None
            return record.content
        except Exception as e:
            logger.warning(f"failed to load skill guide (degraded to empty): user={user_id}, skill={name}, error={e}")
            return None

    # ── 运行时缓存刷新 ────────────────────────────────────
    async def _refresh_runtime(self) -> None:
        """技能内容/启停变化后刷新运行时缓存与提示词索引(失败不影响写入结果)"""
        if self._skill_service is None:
            return
        try:
            from app.domain.skills.cache.prompt_cache import SkillsPromptCache
            await self._skill_service.refresh()
            await SkillsPromptCache.refresh(self._skill_service)
        except Exception as e:
            logger.warning(f"skill runtime cache refresh failed (does not affect saved data): {e}")

    async def usage_stats(self) -> List[dict]:
        """管理端: 按稳定技能ID聚合使用效果, 并补充技能名"""
        async with self._uow_factory() as uow:
            rows = await uow.skill_catalog.usage_stats_by_skill_id()
            out = []
            for skill_id, stat in rows:
                skill = await uow.skill_catalog.get_skill(skill_id, include_content=False)
                out.append({
                    "skill_id": skill_id,
                    "skill_name": skill.name if skill else "",
                    "uses": stat.uses,
                    "tool_success_rate": round(stat.tool_success_rate, 3),
                    "session_done_rate": round(stat.session_done_rate, 3),
                })
        return out