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
import logging
from datetime import datetime
from typing import (
    List,
    Optional,
    Tuple,
)

from app.domain.ports.llm.llm import LLM
from app.domain.skills.models.skill_catalog import (
    SKILL_REVIEW_APPROVED,
    SKILL_REVIEW_PENDING,
    SKILL_REVIEW_REJECTED,
    SKILL_SCOPE_PERSONAL,
    SKILL_SCOPE_PUBLIC,
    SKILL_SCOPE_SYSTEM,
    SKILL_STATUS_ARCHIVED,
    SKILL_STATUS_DRAFT,
    SKILL_STATUS_PUBLISHED,
    SkillAsset,
    SkillListEntry,
    SkillRecord,
    SkillStats,
    SkillUserState,
    SkillVersion,
)
from app.domain.ports.storage.uow import IUnitOfWork
from app.core.config import get_settings
from app.application.skills.skill_catalog_errors import (  # noqa: F401 兼容再导出
    SkillAccessError,
    SkillForbiddenError,
)
from app.application.skills.skill_catalog_creation import SkillCreationMixin
from app.application.skills.skill_catalog_draft import SkillDraftMixin

logger = logging.getLogger(__name__)

_PUBLIC_SCOPES = (SKILL_SCOPE_SYSTEM, SKILL_SCOPE_PUBLIC)
# 对话提炼: 回答下限(内容不足不提炼)/送审截断(控制成本)/LLM硬超时(秒)
# 送审文本控制字符清洗(保留\n\t)——会话消息可能残留历史工具输出字符,
# 直接进LLM请求体会破坏JSON序列化(与routine_service同因)


class SkillCatalogService(SkillCreationMixin, SkillDraftMixin):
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


    # ── 对话提炼(只生成草稿) ──────────────────────────────


    # ── 个人技能沉淀/索引/指南(skill_save 工具与对话注入共用) ──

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