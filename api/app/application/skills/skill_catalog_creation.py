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

"""技能中心写入 Mixin：创建、编辑、上传与对话保存。

承载 create_personal（输入校验/元数据归一化/归档恢复/配额新建）、
update_personal、parse_package、save_package 与 save_skill，保持原事务边界、
版本追加、配额检查与返回契约。
"""
import logging
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional, Tuple

from app.application.skills.skill_catalog_errors import SkillForbiddenError
from app.application.skills.skill_catalog_limits import _MAX_BODY_CHARS
from app.domain.skills.authoring.package_parser import (
    build_parse_result,
    compose_skill_markdown,
    decode_asset_bytes,
    guess_media_type,
    sha256_hex,
)
from app.domain.skills.authoring.spec_validator import validate_skill_spec
from app.domain.skills.models.skill_catalog import (
    SKILL_REVIEW_APPROVED,
    SKILL_SCOPE_PERSONAL,
    SKILL_SOURCE_CONVERSATION,
    SKILL_SOURCE_IMPORTED,
    SKILL_SOURCE_USER_CREATED,
    SKILL_STATUS_ARCHIVED,
    SKILL_STATUS_PUBLISHED,
    SkillAsset,
    SkillPackageParseResult,
    SkillRecord,
    SkillVersion,
)
from app.domain.ports.storage.uow import IUnitOfWork

logger = logging.getLogger(__name__)


@dataclass
class _PersonalSkillDraft:
    """个人技能创建/恢复的归一化输入"""

    name: str
    description: str
    content: str
    meta: Dict[str, Any]
    raw: str
    digest: str
    status: str
    source_type: str
    source_session_id: str
    source_message_id: str
    assets: List[SkillAsset]


class SkillCreationMixin:
    """技能中心写路径职责"""

    def _normalize_personal_skill_draft(
            self,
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
    ) -> _PersonalSkillDraft:
        """校验技能规范并归一化元数据、Markdown 原文与内容摘要"""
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
        return _PersonalSkillDraft(
            name=name,
            description=description,
            content=content,
            meta=meta,
            raw=raw,
            digest=digest,
            status=status,
            source_type=source_type,
            source_session_id=source_session_id,
            source_message_id=source_message_id,
            assets=list(assets or []),
        )

    async def _restore_archived_personal_skill(
            self, uow: IUnitOfWork, existing: SkillRecord,
            draft: _PersonalSkillDraft, user_id: str,
    ) -> SkillRecord:
        """同名已归档技能恢复：追加版本并重置为个人已审核状态"""
        # 同名技能已归档: 软删除记录仍占用唯一名称, 直接恢复并追加版本(历史版本保留)
        await uow.skill_catalog.create_version(
            existing.id,
            SkillVersion(
                id="", skill_id=existing.id, version_no=0,
                content=draft.raw, body=draft.content, metadata=draft.meta,
                content_hash=draft.digest, author_user_id=user_id, change_note="恢复归档技能",
            ),
            assets=draft.assets,
        )
        return await uow.skill_catalog.update_skill_fields(
            existing.id,
            description=draft.description,
            category=draft.meta.get("category") or "",
            tags=draft.meta.get("tags") or [],
            keywords=draft.meta.get("keywords") or [],
            file_extensions=draft.meta.get("file_extensions") or [],
            status=draft.status,
            visibility="private",
            enabled=True,
            # 新内容未经审核: 统一恢复为个人技能, 公开需属主重新提交审核
            scope=SKILL_SCOPE_PERSONAL,
            review_status=SKILL_REVIEW_APPROVED,
            review_reason="",
            source_type=draft.source_type,
            source_session_id=draft.source_session_id or "",
            source_message_id=draft.source_message_id or "",
        )

    async def _create_new_personal_skill(
            self, uow: IUnitOfWork, draft: _PersonalSkillDraft, user_id: str,
    ) -> SkillRecord:
        """新建个人技能：配额检查后创建技能与首版本"""
        await self._ensure_personal_quota(uow, user_id)
        record = SkillRecord(
            id="", name=draft.name, description=draft.description,
            category=draft.meta.get("category") or "",
            tags=draft.meta.get("tags") or [],
            keywords=draft.meta.get("keywords") or [],
            file_extensions=draft.meta.get("file_extensions") or [],
            scope=SKILL_SCOPE_PERSONAL,
            source_type=draft.source_type,
            status=draft.status,
            visibility="private",
            owner_user_id=user_id,
            enabled=True,
            metadata=draft.meta,
            requires=dict(draft.meta.get("requires") or {}),
            dependency=dict(draft.meta.get("dependency") or {}),
            source_session_id=draft.source_session_id or "",
            source_message_id=draft.source_message_id or "",
        )
        return await uow.skill_catalog.create_skill(record, SkillVersion(
            id="", skill_id="", version_no=1,
            content=draft.raw, body=draft.content, metadata=draft.meta,
            content_hash=draft.digest, author_user_id=user_id, change_note="创建技能",
        ), assets=draft.assets)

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
        draft = self._normalize_personal_skill_draft(
            name=name, description=description, content=content,
            category=category, tags=tags, keywords=keywords,
            file_extensions=file_extensions, source_type=source_type,
            source_session_id=source_session_id, source_message_id=source_message_id,
            assets=assets, status=status, metadata=metadata, raw_content=raw_content,
        )

        async with self._uow_factory() as uow:
            existing = await uow.skill_catalog.get_by_name(
                draft.name, owner_user_id=user_id, include_content=True, include_archived=True,
            )
            if existing is not None and existing.status != SKILL_STATUS_ARCHIVED:
                raise ValueError(f"技能名已存在: {draft.name}")
            if existing is not None:
                created = await self._restore_archived_personal_skill(
                    uow, existing, draft, user_id,
                )
            else:
                created = await self._create_new_personal_skill(uow, draft, user_id)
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

