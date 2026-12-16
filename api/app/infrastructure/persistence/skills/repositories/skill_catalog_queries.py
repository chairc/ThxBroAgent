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
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import and_, func, or_, select, true, update

from app.domain.skills.models.skill_catalog import (
    SKILL_REVIEW_APPROVED,
    SKILL_SCOPE_PERSONAL,
    SKILL_SCOPE_PUBLIC,
    SKILL_SCOPE_SYSTEM,
    SKILL_STATUS_ARCHIVED,
    SKILL_STATUS_DRAFT,
    SkillAsset,
    SkillRecord,
    SkillVersion,
)
from app.infrastructure.persistence.skills.models.skill_catalog import (
    SkillModel,
    SkillUserStateModel,
    SkillVersionModel,
)
from app.infrastructure.persistence.identity.models.user import UserModel


from app.infrastructure.persistence.skills.repositories.skill_catalog_mapping import (
    _row_to_record, content_hash,
)


class SkillCatalogQueriesMixin:
    """技能目录仓储的 catalog queries职责。"""

    async def _with_content(self, row: SkillModel) -> SkillRecord:
        version = None
        if row.current_version_id:
            version = await self.db_session.get(SkillVersionModel, row.current_version_id)
        return _row_to_record(row, version, include_content=True)

    async def list_skills(
            self,
            *,
            viewer_user_id: str,
            is_admin: bool = False,
            q: str = "",
            scope: str = "",
            source_type: str = "",
            category: str = "",
            tag: str = "",
            status: str = "",
            owner_user_id: str = "",
            include_archived: bool = False,
            include_disabled: bool = True,
            sort: str = "updated",
            page: int = 1,
            page_size: int = 20,
    ) -> Tuple[List[SkillRecord], int]:
        """列出技能

        Args:
            viewer_user_id: 参数
            is_admin: 参数
            q: 搜索关键词
            scope: 作用域
            source_type: 参数
            category: 参数
            tag: 参数
            status: 状态
            owner_user_id: 归属用户 ID
            include_archived: 参数
            include_disabled: 参数
            sort: 参数
            page: 页码
            page_size: 每页数量
        """
        conditions = []
        if not include_archived:
            conditions.append(SkillModel.status != SKILL_STATUS_ARCHIVED)
        if status:
            conditions.append(SkillModel.status == status)

        if not is_admin:
            # 可访问范围: 系统技能 + 已审核通过的公开技能 + 当前用户拥有的技能
            # D3: 公开技能必须审核通过才对他人可见; 待审/驳回状态仅属主自己可见
            conditions.append(or_(
                SkillModel.scope == SKILL_SCOPE_SYSTEM,
                and_(
                    SkillModel.scope == SKILL_SCOPE_PUBLIC,
                    SkillModel.review_status == SKILL_REVIEW_APPROVED,
                ),
                SkillModel.owner_user_id == viewer_user_id,
            ))
            # 草稿仅属主可见
            conditions.append(or_(
                SkillModel.status != SKILL_STATUS_DRAFT,
                SkillModel.owner_user_id == viewer_user_id,
            ))
            # 管理端已停用的技能对用户不展示(技能中心用户视角不可见)
            conditions.append(SkillModel.enabled.is_(True))
        elif not include_disabled:
            # 技能中心页面: 管理员视角同样不展示已停用技能(治理入口在技能管理页)
            conditions.append(SkillModel.enabled.is_(True))
        if owner_user_id:
            conditions.append(SkillModel.owner_user_id == owner_user_id)
        if scope:
            conditions.append(SkillModel.scope == scope)
        if source_type:
            conditions.append(SkillModel.source_type == source_type)
        if category:
            conditions.append(SkillModel.category == category)
        if tag:
            conditions.append(SkillModel.tags.contains([tag]))
        if q:
            like = f"%{q.strip()}%"
            conditions.append(or_(
                SkillModel.name.ilike(like),
                SkillModel.description.ilike(like),
                SkillModel.category.ilike(like),
            ))

        where = and_(*conditions) if conditions else true()
        total = int((await self.db_session.execute(
            select(func.count()).select_from(SkillModel).where(where)
        )).scalar() or 0)

        order = SkillModel.name.asc() if sort == "name" else SkillModel.updated_at.desc()
        page = max(1, int(page or 1))
        page_size = min(100, max(1, int(page_size or 20)))
        rows = (await self.db_session.execute(
            select(SkillModel)
            .where(where)
            # 启用的技能排在停用之前(管理端治理视图), 组内保持原有排序
            .order_by(SkillModel.enabled.desc(), order)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )).scalars().all()
        return [_row_to_record(r, include_content=False) for r in rows], total

    async def count_personal_by_owner(
            self, owner_user_id: str, include_archived: bool = True,
    ) -> int:
        """统计归属方的个人资产数

        Args:
            owner_user_id: 归属用户 ID
            include_archived: 参数
        """
        conditions = [
            SkillModel.scope == SKILL_SCOPE_PERSONAL,
            SkillModel.owner_user_id == owner_user_id,
        ]
        if not include_archived:
            conditions.append(SkillModel.status != SKILL_STATUS_ARCHIVED)
        stmt = select(func.count()).select_from(SkillModel).where(*conditions)
        return int((await self.db_session.execute(stmt)).scalar() or 0)

    async def archive_personal_by_owner(self, owner_user_id: str) -> int:
        """按归属归档个人资产

        Args:
            owner_user_id: 归属用户 ID
        """
        result = await self.db_session.execute(
            update(SkillModel)
            .where(
                SkillModel.scope == SKILL_SCOPE_PERSONAL,
                SkillModel.owner_user_id == owner_user_id,
                SkillModel.status != SKILL_STATUS_ARCHIVED,
            )
            .values(status=SKILL_STATUS_ARCHIVED, enabled=False, updated_at=datetime.now())
        )
        return int(result.rowcount or 0)

    async def count_personal_by_owner_grouped(self) -> List[Tuple[str, int]]:
        """按属主分组统计在用的个人技能数(资产总览, 单条聚合)"""
        stmt = (
            select(SkillModel.owner_user_id, func.count(SkillModel.id))
            .where(
                SkillModel.scope == SKILL_SCOPE_PERSONAL,
                SkillModel.status != SKILL_STATUS_ARCHIVED,
                SkillModel.owner_user_id != "",
            )
            .group_by(SkillModel.owner_user_id)
        )
        rows = (await self.db_session.execute(stmt)).all()
        return [(owner, int(count)) for owner, count in rows]

    async def list_reviews(
            self, review_status: str, page: int = 1, page_size: int = 20,
    ) -> Tuple[List[SkillRecord], int]:
        """列出审核记录

        Args:
            review_status: 参数
            page: 页码
            page_size: 每页数量
        """
        conditions = [
            SkillModel.review_status == review_status,
            SkillModel.status != SKILL_STATUS_ARCHIVED,
        ]
        total = int((await self.db_session.execute(
            select(func.count()).select_from(SkillModel).where(*conditions)
        )).scalar() or 0)
        page = max(1, int(page or 1))
        page_size = min(100, max(1, int(page_size or 20)))
        rows = (await self.db_session.execute(
            select(SkillModel)
            .where(*conditions)
            .order_by(SkillModel.submitted_at.asc().nullslast(), SkillModel.updated_at.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )).scalars().all()
        return [_row_to_record(r, include_content=False) for r in rows], total

    async def set_version_review_status(self, version_id: str, review_status: str) -> bool:
        """设置版本审核状态

        Args:
            version_id: 版本 ID
            review_status: 参数
        """
        result = await self.db_session.execute(
            update(SkillVersionModel)
            .where(SkillVersionModel.id == version_id)
            .values(review_status=review_status)
        )
        await self.db_session.flush()
        return bool(result.rowcount)

    @staticmethod
    def _orphan_skill_filter():
        """孤儿个人技能过滤条件: scope=personal, owner 非空且用户不存在

        已归档技能不纳入: 归档即已处置, 不再需要人工清理, 避免删号后
        归档技能持续堆积成孤儿噪声。
        """
        return (
            SkillModel.scope == SKILL_SCOPE_PERSONAL,
            SkillModel.owner_user_id != "",
            SkillModel.owner_user_id.not_in(select(UserModel.id)),
            SkillModel.status != SKILL_STATUS_ARCHIVED,
        )

    async def count_orphan_skills(self) -> int:
        """统计属主已不存在的个人技能(孤儿资产报告)"""
        stmt = select(func.count()).select_from(SkillModel).where(
            *self._orphan_skill_filter(),
        )
        return int((await self.db_session.execute(stmt)).scalar() or 0)

    async def list_orphan_skill_sample(
            self, limit: int = 20,
    ) -> List[Tuple[str, str, str]]:
        """抽样列出无归属技能

        Args:
            limit: 返回数量上限
        """
        stmt = (
            select(SkillModel.id, SkillModel.name, SkillModel.owner_user_id)
            .where(*self._orphan_skill_filter())
            .order_by(SkillModel.updated_at.asc())
            .limit(limit)
        )
        rows = (await self.db_session.execute(stmt)).all()
        return [(skill_id, name, owner) for skill_id, name, owner in rows]

    async def archive_orphan_skills(self) -> int:
        """批量归档属主已不存在的个人技能(不删数据), 返回归档条数"""
        result = await self.db_session.execute(
            update(SkillModel)
            .where(
                *self._orphan_skill_filter(),
                SkillModel.status != SKILL_STATUS_ARCHIVED,
            )
            .values(status=SKILL_STATUS_ARCHIVED, enabled=False, updated_at=datetime.now())
        )
        return int(result.rowcount or 0)

    async def get_skill(self, skill_id: str, include_content: bool = True) -> Optional[SkillRecord]:
        """查询技能

        Args:
            skill_id: 技能 ID
            include_content: 参数
        """
        row = await self.db_session.get(SkillModel, skill_id)
        if row is None:
            return None
        if not include_content:
            return _row_to_record(row, include_content=False)
        return await self._with_content(row)

    async def get_by_name(
            self, name: str, owner_user_id: str = "", include_content: bool = True,
            include_archived: bool = False,
    ) -> Optional[SkillRecord]:
        """按名称查询技能目录

        Args:
            name: 名称
            owner_user_id: 归属用户 ID
            include_content: 参数
            include_archived: 是否包含归档记录
        """
        conditions = [
            SkillModel.name == name,
            SkillModel.owner_user_id == (owner_user_id or ""),
        ]
        if not include_archived:
            conditions.append(SkillModel.status != SKILL_STATUS_ARCHIVED)
        row = (await self.db_session.execute(
            select(SkillModel).where(*conditions).limit(1)
        )).scalar_one_or_none()
        if row is None:
            return None
        if not include_content:
            return _row_to_record(row, include_content=False)
        return await self._with_content(row)

    async def list_by_owner(
            self, user_id: str, include_content: bool = False, limit: int = 200,
    ) -> List[SkillRecord]:
        """按归属列出技能目录

        Args:
            user_id: 用户 ID
            include_content: 参数
            limit: 返回数量上限
        """
        rows = (await self.db_session.execute(
            select(SkillModel)
            .where(
                SkillModel.owner_user_id == user_id,
                SkillModel.status != SKILL_STATUS_ARCHIVED,
            )
            .order_by(SkillModel.updated_at.desc())
            .limit(limit)
        )).scalars().all()
        out: List[SkillRecord] = []
        for row in rows:
            out.append(await self._with_content(row) if include_content else _row_to_record(row, include_content=False))
        return out

    async def _list_related(self, user_id: str, field, limit: int) -> List[SkillRecord]:
        stmt = (
            select(SkillModel)
            .join(SkillUserStateModel, SkillUserStateModel.skill_id == SkillModel.id)
            .where(
                SkillUserStateModel.user_id == user_id,
                field.is_(True),
                SkillModel.status != SKILL_STATUS_ARCHIVED,
            )
            .order_by(SkillModel.updated_at.desc())
            .limit(limit)
        )
        rows = (await self.db_session.execute(stmt)).scalars().all()
        return [_row_to_record(r, include_content=False) for r in rows]

    async def list_installed(self, user_id: str, limit: int = 200) -> List[SkillRecord]:
        """列出已安装技能

        Args:
            user_id: 用户 ID
            limit: 返回数量上限
        """
        return await self._list_related(user_id, SkillUserStateModel.installed, limit)

    async def list_favorites(self, user_id: str, limit: int = 200) -> List[SkillRecord]:
        """列出收藏记录

        Args:
            user_id: 用户 ID
            limit: 返回数量上限
        """
        return await self._list_related(user_id, SkillUserStateModel.favorite, limit)

    async def _list_related_paged(
            self, user_id: str, field, page: int = 1, page_size: int = 20, q: str = "",
    ) -> Tuple[List[SkillRecord], int]:
        """分页查询用户已安装/已收藏技能(join 用户状态, 返回列表与总数)"""
        conditions = [
            SkillUserStateModel.user_id == user_id,
            field.is_(True),
            SkillModel.status != SKILL_STATUS_ARCHIVED,
            # 管理端已停用的技能不在用户视角展示(已安装/已收藏同样过滤)
            SkillModel.enabled.is_(True),
        ]
        if q:
            like = f"%{q.strip()}%"
            conditions.append(or_(
                SkillModel.name.ilike(like),
                SkillModel.description.ilike(like),
                SkillModel.category.ilike(like),
            ))
        where = and_(*conditions)
        total = int((await self.db_session.execute(
            select(func.count())
            .select_from(SkillModel)
            .join(SkillUserStateModel, SkillUserStateModel.skill_id == SkillModel.id)
            .where(where)
        )).scalar() or 0)
        page = max(1, int(page or 1))
        page_size = min(100, max(1, int(page_size or 20)))
        rows = (await self.db_session.execute(
            select(SkillModel)
            .join(SkillUserStateModel, SkillUserStateModel.skill_id == SkillModel.id)
            .where(where)
            .order_by(SkillModel.updated_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )).scalars().all()
        return [_row_to_record(r, include_content=False) for r in rows], total

    async def list_installed_paged(
            self, user_id: str, page: int = 1, page_size: int = 20, q: str = "",
    ) -> Tuple[List[SkillRecord], int]:
        """分页列出已安装技能

        Args:
            user_id: 用户 ID
            page: 页码
            page_size: 每页数量
            q: 搜索关键词
        """
        return await self._list_related_paged(user_id, SkillUserStateModel.installed, page, page_size, q)

    async def list_favorites_paged(
            self, user_id: str, page: int = 1, page_size: int = 20, q: str = "",
    ) -> Tuple[List[SkillRecord], int]:
        """分页列出收藏记录

        Args:
            user_id: 用户 ID
            page: 页码
            page_size: 每页数量
            q: 搜索关键词
        """
        return await self._list_related_paged(user_id, SkillUserStateModel.favorite, page, page_size, q)

    async def create_skill(
            self,
            skill: SkillRecord,
            version: SkillVersion,
            assets: Optional[List[SkillAsset]] = None,
    ) -> SkillRecord:
        """创建技能

        Args:
            skill: 参数
            version: 参数
            assets: 参数
        """
        now = datetime.now()
        skill.id = skill.id or str(uuid.uuid4())
        version.id = version.id or str(uuid.uuid4())
        version.skill_id = skill.id
        version.version_no = version.version_no or 1
        version.content_hash = version.content_hash or content_hash(version.content)

        self.db_session.add(SkillModel(
            id=skill.id,
            name=skill.name,
            description=skill.description or "",
            category=(skill.category or "")[:64],
            tags=skill.tags or [],
            keywords=skill.keywords or [],
            file_extensions=skill.file_extensions or [],
            scope=skill.scope or "personal",
            source_type=skill.source_type or "user_created",
            status=skill.status or "published",
            visibility=skill.visibility or "private",
            owner_user_id=skill.owner_user_id or "",
            enabled=bool(skill.enabled),
            current_version_id=version.id,
            current_version_no=version.version_no,
            content_hash=version.content_hash,
            metadata_json=version.metadata or {},
            requires_json=skill.requires or {},
            dependency_json=skill.dependency or {},
            source_session_id=skill.source_session_id or "",
            source_message_id=skill.source_message_id or "",
            created_at=now,
            updated_at=now,
        ))
        await self.db_session.flush()
        await self._insert_version(version)
        await self._insert_assets(skill.id, version.id, assets or [])
        return await self._with_content(await self.db_session.get(SkillModel, skill.id))

    async def update_skill_fields(self, skill_id: str, **fields) -> Optional[SkillRecord]:
        """更新技能字段

        Args:
            skill_id: 技能 ID
        """
        allowed = {
            "name", "description", "category", "tags", "keywords", "file_extensions",
            "scope", "source_type", "status", "visibility", "enabled",
            "review_status", "review_reason", "reviewed_by", "reviewed_at", "submitted_at",
            "source_session_id", "source_message_id",
        }
        values: Dict[str, Any] = {k: v for k, v in fields.items() if k in allowed}
        if not values:
            return await self.get_skill(skill_id)
        values["updated_at"] = datetime.now()
        await self.db_session.execute(
            update(SkillModel).where(SkillModel.id == skill_id).values(**values)
        )
        return await self.get_skill(skill_id)

    async def archive_skill(self, skill_id: str) -> bool:
        """归档技能

        Args:
            skill_id: 技能 ID
        """
        result = await self.db_session.execute(
            update(SkillModel)
            .where(SkillModel.id == skill_id, SkillModel.status != SKILL_STATUS_ARCHIVED)
            .values(status=SKILL_STATUS_ARCHIVED, enabled=False, updated_at=datetime.now())
        )
        return bool(result.rowcount)
