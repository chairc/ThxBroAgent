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

"""基于 PostgreSQL 的文件库仓储实现。

负责文件库树、正文全文索引、共享继承、收藏与配额用量的持久化；
树遍历使用递归 CTE，正文索引复用 knowledge 的 CJK 分词产出的词元文本。
"""
import logging
from datetime import datetime
from typing import List, Optional, Tuple

from sqlalchemy import case, delete, func, literal, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.drive.models.drive import (
    DriveContent,
    DriveEntry,
    DriveQuota,
    DriveShare,
    DriveShareLink,
    DriveUsage,
)
from app.domain.drive.repositories.drive_repository import DriveRepository
from app.infrastructure.persistence.drive.models.drive import (
    DriveContentModel,
    DriveEntryModel,
    DriveFavoriteModel,
    DriveQuotaModel,
    DriveShareLinkModel,
    DriveShareModel,
    DriveUsageModel,
)

logger = logging.getLogger(__name__)


class DBDriveRepository(DriveRepository):
    """文件库数据库仓储"""

    def __init__(self, db_session: AsyncSession) -> None:
        self.db_session = db_session

    # ==================== 树节点 ====================

    async def save_entry(self, entry: DriveEntry) -> None:
        """保存或更新树节点

        Args:
            entry: 树节点
        """
        record = await self._get_entry_model(entry.id)
        if record is None:
            self.db_session.add(DriveEntryModel.from_domain(entry))
        else:
            record.update_from_domain(entry)
        await self.db_session.flush()

    async def get_entry(self, entry_id: str) -> Optional[DriveEntry]:
        """按 ID 查询树节点

        Args:
            entry_id: 节点 ID
        """
        record = await self._get_entry_model(entry_id)
        return record.to_domain() if record is not None else None

    async def list_entries(
            self,
            owner_id: str,
            parent_id: Optional[str],
    ) -> List[DriveEntry]:
        """列出指定父目录下的节点

        Args:
            owner_id: 归属用户
            parent_id: 父目录 ID(null=根目录)
        """
        stmt = select(DriveEntryModel).where(DriveEntryModel.owner_id == owner_id)
        stmt = self._filter_parent(stmt, parent_id)
        # 文件夹优先，其次按更新时间倒序
        type_order = case((DriveEntryModel.entry_type == "folder", 0), else_=1)
        stmt = stmt.order_by(type_order, DriveEntryModel.updated_at.desc())
        result = await self.db_session.execute(stmt)
        return [record.to_domain() for record in result.scalars().all()]

    async def list_favorite_entries(self, user_id: str) -> List[DriveEntry]:
        """列出用户收藏的节点

        Args:
            user_id: 用户 ID
        """
        stmt = (
            select(DriveEntryModel)
            .join(DriveFavoriteModel, DriveFavoriteModel.entry_id == DriveEntryModel.id)
            .where(DriveFavoriteModel.user_id == user_id)
            .order_by(DriveFavoriteModel.created_at.desc())
        )
        result = await self.db_session.execute(stmt)
        return [record.to_domain() for record in result.scalars().all()]

    async def list_shared_entries(self, user_id: str) -> List[DriveEntry]:
        """列出共享给用户的节点(含共享文件夹的后代)

        Args:
            user_id: 用户 ID
        """
        shared_tree = self._shared_tree_cte(user_id)
        stmt = (
            select(DriveEntryModel)
            .where(DriveEntryModel.id.in_(select(shared_tree.c.id)))
            .order_by(DriveEntryModel.updated_at.desc())
        )
        result = await self.db_session.execute(stmt)
        return [record.to_domain() for record in result.scalars().all()]

    async def search_entries(
            self,
            user_id: str,
            query_text: str,
            query_tokens: str,
            limit: int,
    ) -> List[DriveEntry]:
        """按权限范围检索节点名称与正文

        Args:
            user_id: 用户 ID
            query_text: 名称模糊匹配文本
            query_tokens: 正文 FTS 词元(空串=仅匹配名称)
            limit: 返回上限
        """
        shared_tree = self._shared_tree_cte(user_id)
        stmt = (
            select(DriveEntryModel)
            .outerjoin(
                DriveContentModel,
                DriveContentModel.entry_id == DriveEntryModel.id,
            )
            .where(
                or_(
                    DriveEntryModel.owner_id == user_id,
                    DriveEntryModel.id.in_(select(shared_tree.c.id)),
                )
            )
        )
        name_condition = DriveEntryModel.name.contains(query_text, autoescape=True)
        if query_tokens:
            ts_query = func.to_tsquery("simple", query_tokens)
            stmt = stmt.where(
                or_(
                    name_condition,
                    DriveContentModel.search_vector.op("@@")(ts_query),
                )
            ).order_by(
                func.ts_rank(DriveContentModel.search_vector, ts_query).desc(),
                DriveEntryModel.updated_at.desc(),
            )
        else:
            stmt = stmt.where(name_condition).order_by(DriveEntryModel.updated_at.desc())
        stmt = stmt.limit(limit)
        result = await self.db_session.execute(stmt)
        return [record.to_domain() for record in result.scalars().all()]

    async def find_child_by_name(
            self,
            owner_id: str,
            parent_id: Optional[str],
            name: str,
            exclude_id: str = "",
    ) -> Optional[DriveEntry]:
        """按同级名称查询节点(重名校验)

        Args:
            owner_id: 归属用户
            parent_id: 父目录 ID
            name: 节点名称
            exclude_id: 排除的节点 ID(更新时排除自身)
        """
        stmt = select(DriveEntryModel).where(
            DriveEntryModel.owner_id == owner_id,
            DriveEntryModel.name == name,
        )
        stmt = self._filter_parent(stmt, parent_id)
        if exclude_id:
            stmt = stmt.where(DriveEntryModel.id != exclude_id)
        result = await self.db_session.execute(stmt)
        record = result.scalars().first()
        return record.to_domain() if record is not None else None

    async def delete_entry(self, entry_id: str) -> None:
        """删除节点(数据库级联删除子树与关联记录)

        Args:
            entry_id: 节点 ID
        """
        await self.db_session.execute(
            delete(DriveEntryModel).where(DriveEntryModel.id == entry_id)
        )

    async def list_ancestor_ids(self, entry_id: str) -> List[str]:
        """查询节点的祖先链(不含自身，由近到远)

        Args:
            entry_id: 节点 ID
        """
        base = (
            select(
                DriveEntryModel.id,
                DriveEntryModel.parent_id,
                literal(0).label("depth"),
            )
            .where(DriveEntryModel.id == entry_id)
            .cte("drive_ancestors", recursive=True)
        )
        recursive = select(
            DriveEntryModel.id,
            DriveEntryModel.parent_id,
            (base.c.depth + 1).label("depth"),
        ).join(base, DriveEntryModel.id == base.c.parent_id)
        ancestors = base.union_all(recursive)
        stmt = (
            select(ancestors.c.id)
            .where(ancestors.c.id != entry_id)
            .order_by(ancestors.c.depth)
        )
        result = await self.db_session.execute(stmt)
        return [row[0] for row in result.all()]

    async def list_descendant_ids(self, entry_id: str) -> List[str]:
        """查询节点的全部后代(不含自身)

        Args:
            entry_id: 节点 ID
        """
        base = (
            select(
                DriveEntryModel.id,
                DriveEntryModel.parent_id,
                literal(0).label("depth"),
            )
            .where(DriveEntryModel.id == entry_id)
            .cte("drive_descendants", recursive=True)
        )
        recursive = select(
            DriveEntryModel.id,
            DriveEntryModel.parent_id,
            (base.c.depth + 1).label("depth"),
        ).join(base, DriveEntryModel.parent_id == base.c.id)
        descendants = base.union_all(recursive)
        stmt = select(descendants.c.id).where(descendants.c.id != entry_id)
        result = await self.db_session.execute(stmt)
        return [row[0] for row in result.all()]

    async def list_file_ids(self, entry_id: str) -> List[str]:
        """查询节点及其后代关联的文件 ID(删除时清理对象用)

        Args:
            entry_id: 节点 ID
        """
        base = (
            select(
                DriveEntryModel.id,
                DriveEntryModel.parent_id,
                DriveEntryModel.file_id,
            )
            .where(DriveEntryModel.id == entry_id)
            .cte("drive_file_tree", recursive=True)
        )
        recursive = select(
            DriveEntryModel.id,
            DriveEntryModel.parent_id,
            DriveEntryModel.file_id,
        ).join(base, DriveEntryModel.parent_id == base.c.id)
        tree = base.union_all(recursive)
        stmt = select(tree.c.file_id).where(tree.c.file_id.is_not(None))
        result = await self.db_session.execute(stmt)
        return [row[0] for row in result.all()]

    async def sum_subtree_bytes(self, entry_id: str) -> int:
        """统计节点及其后代的占用字节(删除时扣减配额用)

        Args:
            entry_id: 节点 ID
        """
        base = (
            select(
                DriveEntryModel.id,
                DriveEntryModel.parent_id,
                DriveEntryModel.size_bytes,
            )
            .where(DriveEntryModel.id == entry_id)
            .cte("drive_size_tree", recursive=True)
        )
        recursive = select(
            DriveEntryModel.id,
            DriveEntryModel.parent_id,
            DriveEntryModel.size_bytes,
        ).join(base, DriveEntryModel.parent_id == base.c.id)
        tree = base.union_all(recursive)
        stmt = select(func.coalesce(func.sum(tree.c.size_bytes), 0))
        result = await self.db_session.execute(stmt)
        return int(result.scalar_one() or 0)

    async def set_export_file_id(self, entry_id: str, file_id: Optional[str]) -> None:
        """仅更新文本节点的导出文件指针(不改变 updated_at)

        Args:
            entry_id: 节点 ID
            file_id: 导出文件 ID(null=清除)
        """
        await self.db_session.execute(
            update(DriveEntryModel)
            .where(DriveEntryModel.id == entry_id)
            .values(
                file_id=file_id,
                # 显式写回原值，避免 onupdate 在生成快照时推进乐观锁版本
                updated_at=DriveEntryModel.updated_at,
            )
        )

    # ==================== 正文 ====================

    async def save_content(self, content: DriveContent, vector_text: str = "") -> None:
        """保存文本正文并重建全文检索向量

        Args:
            content: 文本正文
            vector_text: 以空格分隔的检索词元(空串表示清空索引)
        """
        search_vector = func.to_tsvector("simple", vector_text) if vector_text else None
        now = datetime.now()
        stmt = (
            pg_insert(DriveContentModel)
            .values({
                "entry_id": content.entry_id,
                "text_content": content.text_content,
                "char_count": content.char_count,
                "search_vector": search_vector,
                "updated_at": now,
            })
            .on_conflict_do_update(
                index_elements=[DriveContentModel.entry_id],
                set_={
                    "text_content": content.text_content,
                    "char_count": content.char_count,
                    "search_vector": search_vector,
                    "updated_at": now,
                },
            )
        )
        await self.db_session.execute(stmt)

    async def get_content(self, entry_id: str) -> Optional[DriveContent]:
        """读取文本正文

        Args:
            entry_id: 节点 ID
        """
        stmt = select(DriveContentModel).where(DriveContentModel.entry_id == entry_id)
        result = await self.db_session.execute(stmt)
        record = result.scalars().first()
        return record.to_domain() if record is not None else None

    # ==================== 站内共享 ====================

    async def save_share(self, share: DriveShare) -> None:
        """保存或更新站内共享

        Args:
            share: 共享记录
        """
        stmt = (
            pg_insert(DriveShareModel)
            .values(
                id=share.id,
                entry_id=share.entry_id,
                grantee_user_id=share.grantee_user_id,
                permission=share.permission,
                created_by=share.created_by,
                created_at=share.created_at,
            )
            .on_conflict_do_update(
                index_elements=["entry_id", "grantee_user_id"],
                set_={
                    "permission": share.permission,
                    "created_by": share.created_by,
                },
            )
        )
        await self.db_session.execute(stmt)

    async def get_share(
            self, entry_id: str, grantee_user_id: str,
    ) -> Optional[DriveShare]:
        """查询指定用户的直接共享

        Args:
            entry_id: 节点 ID
            grantee_user_id: 被授权用户
        """
        stmt = select(DriveShareModel).where(
            DriveShareModel.entry_id == entry_id,
            DriveShareModel.grantee_user_id == grantee_user_id,
        )
        result = await self.db_session.execute(stmt)
        record = result.scalars().first()
        return record.to_domain() if record is not None else None

    async def list_shares(self, entry_id: str) -> List[DriveShare]:
        """列出节点的全部直接共享

        Args:
            entry_id: 节点 ID
        """
        stmt = (
            select(DriveShareModel)
            .where(DriveShareModel.entry_id == entry_id)
            .order_by(DriveShareModel.created_at.asc())
        )
        result = await self.db_session.execute(stmt)
        return [record.to_domain() for record in result.scalars().all()]

    async def delete_share(self, entry_id: str, grantee_user_id: str) -> None:
        """删除站内共享

        Args:
            entry_id: 节点 ID
            grantee_user_id: 被授权用户
        """
        await self.db_session.execute(
            delete(DriveShareModel).where(
                DriveShareModel.entry_id == entry_id,
                DriveShareModel.grantee_user_id == grantee_user_id,
            )
        )

    async def get_inherited_permission(
            self, entry_id: str, user_id: str,
    ) -> Optional[str]:
        """查询用户从祖先文件夹继承的最高权限

        Args:
            entry_id: 节点 ID
            user_id: 当前用户
        """
        base = (
            select(DriveEntryModel.id, DriveEntryModel.parent_id)
            .where(DriveEntryModel.id == entry_id)
            .cte("drive_permission_ancestors", recursive=True)
        )
        recursive = select(
            DriveEntryModel.id,
            DriveEntryModel.parent_id,
        ).join(base, DriveEntryModel.id == base.c.parent_id)
        ancestors = base.union_all(recursive)
        stmt = (
            select(DriveShareModel.permission)
            .join(ancestors, DriveShareModel.entry_id == ancestors.c.id)
            .where(
                DriveShareModel.grantee_user_id == user_id,
                ancestors.c.id != entry_id,
            )
        )
        result = await self.db_session.execute(stmt)
        permissions = [row[0] for row in result.all() if row[0]]
        if not permissions:
            return None
        if "editor" in permissions:
            return "editor"
        return "viewer" if "viewer" in permissions else None

    # ==================== 外链 ====================

    async def save_share_link(self, link: DriveShareLink) -> None:
        """保存或更新外链

        Args:
            link: 外链记录
        """
        record = await self.db_session.get(DriveShareLinkModel, link.id)
        if record is None:
            self.db_session.add(DriveShareLinkModel.from_domain(link))
        else:
            record.entry_id = link.entry_id
            record.permission = link.permission
            record.expires_at = link.expires_at
            record.password_hash = link.password_hash
            record.revoked_at = link.revoked_at
        await self.db_session.flush()

    async def get_share_link_by_token(self, token: str) -> Optional[DriveShareLink]:
        """按令牌查询外链

        Args:
            token: 外链令牌
        """
        stmt = select(DriveShareLinkModel).where(DriveShareLinkModel.token == token)
        result = await self.db_session.execute(stmt)
        record = result.scalars().first()
        return record.to_domain() if record is not None else None

    async def get_share_link(self, link_id: str) -> Optional[DriveShareLink]:
        """按 ID 查询外链

        Args:
            link_id: 外链 ID
        """
        record = await self.db_session.get(DriveShareLinkModel, link_id)
        return record.to_domain() if record is not None else None

    async def list_share_links(self, entry_id: str) -> List[DriveShareLink]:
        """列出节点的全部外链

        Args:
            entry_id: 节点 ID
        """
        stmt = (
            select(DriveShareLinkModel)
            .where(DriveShareLinkModel.entry_id == entry_id)
            .order_by(DriveShareLinkModel.created_at.desc())
        )
        result = await self.db_session.execute(stmt)
        return [record.to_domain() for record in result.scalars().all()]

    async def revoke_share_link(self, link_id: str) -> None:
        """撤销外链

        Args:
            link_id: 外链 ID
        """
        await self.db_session.execute(
            update(DriveShareLinkModel)
            .where(DriveShareLinkModel.id == link_id)
            .values(revoked_at=datetime.now())
        )

    # ==================== 收藏 ====================

    async def set_favorite(self, user_id: str, entry_id: str, favorite: bool) -> None:
        """设置或取消收藏

        Args:
            user_id: 用户 ID
            entry_id: 节点 ID
            favorite: True=收藏，False=取消
        """
        if favorite:
            stmt = (
                pg_insert(DriveFavoriteModel)
                .values(user_id=user_id, entry_id=entry_id)
                .on_conflict_do_nothing(index_elements=["user_id", "entry_id"])
            )
            await self.db_session.execute(stmt)
            return
        await self.db_session.execute(
            delete(DriveFavoriteModel).where(
                DriveFavoriteModel.user_id == user_id,
                DriveFavoriteModel.entry_id == entry_id,
            )
        )

    async def list_favorite_ids(self, user_id: str) -> List[str]:
        """列出用户收藏的节点 ID

        Args:
            user_id: 用户 ID
        """
        stmt = (
            select(DriveFavoriteModel.entry_id)
            .where(DriveFavoriteModel.user_id == user_id)
            .order_by(DriveFavoriteModel.created_at.desc())
        )
        result = await self.db_session.execute(stmt)
        return [row[0] for row in result.all()]

    # ==================== 用量与配额 ====================

    async def get_usage(self, user_id: str) -> DriveUsage:
        """读取用户用量(不存在时返回 0)

        Args:
            user_id: 用户 ID
        """
        stmt = select(DriveUsageModel).where(DriveUsageModel.user_id == user_id)
        result = await self.db_session.execute(stmt)
        record = result.scalars().first()
        return record.to_domain() if record is not None else DriveUsage(user_id=user_id)

    async def get_usage_for_update(self, user_id: str) -> DriveUsage:
        """加行锁读取用户用量(配额校验用)

        Args:
            user_id: 用户 ID
        """
        await self._ensure_usage_row(user_id)
        stmt = (
            select(DriveUsageModel)
            .where(DriveUsageModel.user_id == user_id)
            .with_for_update()
        )
        result = await self.db_session.execute(stmt)
        record = result.scalars().first()
        return record.to_domain() if record is not None else DriveUsage(user_id=user_id)

    async def add_usage(self, user_id: str, delta_bytes: int) -> None:
        """原子累加用户用量(下限为 0)

        Args:
            user_id: 用户 ID
            delta_bytes: 增量字节(可为负)
        """
        await self._ensure_usage_row(user_id)
        await self.db_session.execute(
            update(DriveUsageModel)
            .where(DriveUsageModel.user_id == user_id)
            .values(
                used_bytes=func.greatest(DriveUsageModel.used_bytes + delta_bytes, 0),
                updated_at=datetime.now(),
            )
        )

    async def recompute_usage(
            self, user_id: str, extra_bytes: int = 0,
    ) -> DriveUsage:
        """按文件库节点重算用量

        Args:
            user_id: 用户 ID
            extra_bytes: 额外计入的字节数(知识库原文)
        """
        _, total_bytes = await self.sum_entry_sizes(user_id)
        used_bytes = max(total_bytes + max(extra_bytes, 0), 0)
        now = datetime.now()
        stmt = (
            pg_insert(DriveUsageModel)
            .values(user_id=user_id, used_bytes=used_bytes, updated_at=now)
            .on_conflict_do_update(
                index_elements=["user_id"],
                set_={"used_bytes": used_bytes, "updated_at": now},
            )
        )
        await self.db_session.execute(stmt)
        return DriveUsage(user_id=user_id, used_bytes=used_bytes, updated_at=now)

    async def get_quota(self, user_id: str) -> Optional[DriveQuota]:
        """读取单用户配额覆盖值

        Args:
            user_id: 用户 ID
        """
        record = await self.db_session.get(DriveQuotaModel, user_id)
        return record.to_domain() if record is not None else None

    async def set_quota(
            self, user_id: str, quota_bytes: int, updated_by: str,
    ) -> DriveQuota:
        """写入单用户配额覆盖值

        Args:
            user_id: 用户 ID
            quota_bytes: 配额字节(0=不限)
            updated_by: 修改人
        """
        now = datetime.now()
        stmt = (
            pg_insert(DriveQuotaModel)
            .values(
                user_id=user_id,
                quota_bytes=max(quota_bytes, 0),
                updated_by=updated_by,
                updated_at=now,
            )
            .on_conflict_do_update(
                index_elements=["user_id"],
                set_={
                    "quota_bytes": max(quota_bytes, 0),
                    "updated_by": updated_by,
                    "updated_at": now,
                },
            )
        )
        await self.db_session.execute(stmt)
        return DriveQuota(
            user_id=user_id,
            quota_bytes=max(quota_bytes, 0),
            updated_by=updated_by,
            updated_at=now,
        )

    async def sum_entry_sizes(self, owner_id: str) -> Tuple[int, int]:
        """统计用户文件库的文件数与总字节

        Args:
            owner_id: 归属用户

        Returns:
            (文件数, 总字节)
        """
        stmt = select(
            func.count(),
            func.coalesce(func.sum(DriveEntryModel.size_bytes), 0),
        ).where(
            DriveEntryModel.owner_id == owner_id,
            DriveEntryModel.entry_type == "file",
        )
        result = await self.db_session.execute(stmt)
        count, total = result.one()
        return int(count or 0), int(total or 0)

    # ==================== 内部辅助 ====================

    @staticmethod
    def _shared_tree_cte(user_id: str):
        """构建“直接共享 + 后代继承”的递归 CTE"""
        base = (
            select(DriveEntryModel.id, DriveEntryModel.parent_id)
            .join(DriveShareModel, DriveShareModel.entry_id == DriveEntryModel.id)
            .where(DriveShareModel.grantee_user_id == user_id)
            .cte("drive_shared_tree", recursive=True)
        )
        recursive = select(
            DriveEntryModel.id,
            DriveEntryModel.parent_id,
        ).join(base, DriveEntryModel.parent_id == base.c.id)
        return base.union_all(recursive)

    async def _get_entry_model(self, entry_id: str) -> Optional[DriveEntryModel]:
        """按 ID 读取 ORM 节点记录"""
        return await self.db_session.get(DriveEntryModel, entry_id)

    @staticmethod
    def _filter_parent(stmt, parent_id: Optional[str]):
        """按父目录过滤(根目录使用 IS NULL)"""
        if parent_id is None:
            return stmt.where(DriveEntryModel.parent_id.is_(None))
        return stmt.where(DriveEntryModel.parent_id == parent_id)

    async def _ensure_usage_row(self, user_id: str) -> None:
        """确保用量行存在(并发安全)"""
        stmt = (
            pg_insert(DriveUsageModel)
            .values(user_id=user_id, used_bytes=0)
            .on_conflict_do_nothing(index_elements=["user_id"])
        )
        await self.db_session.execute(stmt)
