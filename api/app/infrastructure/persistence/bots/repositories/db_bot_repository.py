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

"""Bot 注册表 PostgreSQL 仓库实现（U1/U2）"""
import logging
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import and_, case, delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.bots.models.bot import (
    BotAclGrant,
    BotDescriptor,
    BotStatus,
    BotTransport,
    BotVersionSnapshot,
    BotVisibility,
    SessionBotMember,
)
from app.infrastructure.persistence.bots.models.bot import (
    BotAclModel,
    BotModel,
    BotVersionModel,
    SessionBotMemberModel,
)
from app.infrastructure.persistence.identity.models.user import UserModel

logger = logging.getLogger(__name__)


class DBBotRepository:
    """基于 PostgreSQL 的 Bot 只读目录与 legacy 回填仓库"""

    def __init__(self, db_session: AsyncSession) -> None:
        self._session = db_session

    async def list_visible(
            self,
            user_id: str,
            role: str,
            scope: str = "usable",
            include_archived: bool = False,
    ) -> List[BotDescriptor]:
        """列出可见的Bot

        Args:
            user_id: 用户 ID
            role: 参数
            scope: 作用域
            include_archived: 参数
        """
        stmt = (
            select(BotModel, BotVersionModel)
            .outerjoin(BotVersionModel, BotVersionModel.id == BotModel.active_version_id)
        )
        if not include_archived:
            stmt = stmt.where(BotModel.status != BotStatus.ARCHIVED.value)

        if scope == "mine":
            stmt = stmt.where(BotModel.owner_user_id == user_id)
        elif scope == "public":
            stmt = stmt.where(BotModel.visibility == BotVisibility.PUBLIC.value)
        elif scope == "managed":
            manage_exists = select(BotAclModel.id).where(
                BotAclModel.bot_id == BotModel.id,
                BotAclModel.permission == "manage",
                or_(
                    and_(
                        BotAclModel.subject_type == "user",
                        BotAclModel.subject_id == user_id,
                    ),
                    and_(
                        BotAclModel.subject_type == "role",
                        BotAclModel.subject_id == role,
                    ),
                ),
            ).exists()
            stmt = stmt.where(or_(
                BotModel.owner_user_id == user_id,
                manage_exists,
            ))
        elif scope != "all":
            acl_exists = select(BotAclModel.id).where(
                BotAclModel.bot_id == BotModel.id,
                BotAclModel.permission.in_(("view", "use")),
                or_(
                    and_(
                        BotAclModel.subject_type == "user",
                        BotAclModel.subject_id == user_id,
                    ),
                    and_(
                        BotAclModel.subject_type == "role",
                        BotAclModel.subject_id == role,
                    ),
                ),
            ).exists()
            stmt = stmt.where(or_(
                BotModel.visibility == BotVisibility.PUBLIC.value,
                BotModel.owner_user_id == user_id,
                acl_exists,
            ))

        stmt = stmt.order_by(BotModel.created_at.desc(), BotModel.id.asc())
        rows = (await self._session.execute(stmt)).all()
        return [self._to_descriptor(bot, version) for bot, version in rows]

    async def get_any(self, bot_id: str) -> Optional[BotDescriptor]:
        """读取任意归属的Bot

        Args:
            bot_id: Bot ID
        """
        stmt = (
            select(BotModel, BotVersionModel)
            .outerjoin(BotVersionModel, BotVersionModel.id == BotModel.active_version_id)
            .where(BotModel.id == bot_id)
        )
        row = (await self._session.execute(stmt)).first()
        return self._to_descriptor(row[0], row[1]) if row else None

    async def list_grants(self, bot_id: str) -> List[BotAclGrant]:
        """列出授权记录

        Args:
            bot_id: Bot ID
        """
        stmt = select(BotAclModel).where(BotAclModel.bot_id == bot_id)
        models = (await self._session.execute(stmt)).scalars().all()
        return [
            BotAclGrant(
                subject_type=model.subject_type,
                subject_id=model.subject_id,
                permission=model.permission,
            )
            for model in models
        ]

    async def list_grants_for_bots(
            self, bot_ids: List[str],
    ) -> Dict[str, List[BotAclGrant]]:
        """列出 Bot 授权记录

        Args:
            bot_ids: 参数
        """
        if not bot_ids:
            return {}
        stmt = select(BotAclModel).where(BotAclModel.bot_id.in_(bot_ids))
        models = (await self._session.execute(stmt)).scalars().all()
        grouped: Dict[str, List[BotAclGrant]] = {}
        for model in models:
            grouped.setdefault(model.bot_id, []).append(BotAclGrant(
                subject_type=model.subject_type,
                subject_id=model.subject_id,
                permission=model.permission,
            ))
        return grouped

    async def list_bound_bots(self) -> List[BotDescriptor]:
        """读取所有绑定 a2a_server 的 Bot（影子 diff 用）"""
        stmt = (
            select(BotModel, BotVersionModel)
            .outerjoin(BotVersionModel, BotVersionModel.id == BotModel.active_version_id)
            .where(BotModel.a2a_server_id.is_not(None))
            .order_by(BotModel.a2a_server_id.asc())
        )
        rows = (await self._session.execute(stmt)).all()
        return [self._to_descriptor(bot, version) for bot, version in rows]

    async def impact_by_owner(self, owner_user_id: str) -> Dict[str, int]:
        """统计归属方的资产影响面

        Args:
            owner_user_id: 归属用户 ID
        """
        stmt = select(
            func.count(BotModel.id),
            func.count(case(
                (BotModel.visibility == BotVisibility.PRIVATE.value, BotModel.id),
            )),
            func.count(case(
                (BotModel.visibility == BotVisibility.TEAM.value, BotModel.id),
            )),
            func.count(case(
                (BotModel.visibility == BotVisibility.PUBLIC.value, BotModel.id),
            )),
        ).where(BotModel.owner_user_id == owner_user_id)
        total, private, team, public = (await self._session.execute(stmt)).one()

        acl_stmt = select(func.count(func.distinct(BotAclModel.bot_id))).where(
            BotAclModel.subject_type == "user",
            BotAclModel.subject_id == owner_user_id,
        )
        acl_shared = int((await self._session.execute(acl_stmt)).scalar() or 0)
        return {
            "total": int(total or 0),
            "private": int(private or 0),
            "team": int(team or 0),
            "public": int(public or 0),
            "acl_shared": acl_shared,
        }

    async def archive_and_transfer_by_owner(
            self, owner_user_id: str, new_owner_user_id: str,
    ) -> int:
        """按归属归档并转移资产

        Args:
            owner_user_id: 归属用户 ID
            new_owner_user_id: 参数
        """
        stmt = (
            update(BotModel)
            .where(BotModel.owner_user_id == owner_user_id)
            .values(
                status=BotStatus.ARCHIVED.value,
                owner_user_id=new_owner_user_id,
            )
        )
        result = await self._session.execute(stmt)
        await self._session.flush()
        return int(result.rowcount or 0)

    async def count_by_owner_grouped(self) -> List[Tuple[str, str, int]]:
        """按归属分组统计数量
        """
        stmt = (
            select(
                BotModel.owner_user_id,
                BotModel.visibility,
                func.count(BotModel.id),
            )
            .where(BotModel.owner_user_id.is_not(None))
            .group_by(BotModel.owner_user_id, BotModel.visibility)
        )
        rows = (await self._session.execute(stmt)).all()
        return [(owner, visibility, int(count)) for owner, visibility, count in rows]

    async def count_orphan_owner(self) -> int:
        """统计无归属记录数
        """
        stmt = select(func.count()).select_from(BotModel).where(
            BotModel.owner_user_id.is_not(None),
            BotModel.owner_user_id.not_in(select(UserModel.id)),
        )
        return int((await self._session.execute(stmt)).scalar() or 0)

    async def list_orphan_owner_sample(
            self, limit: int = 20,
    ) -> List[Tuple[str, str, Optional[str]]]:
        """抽样列出无归属资产

        Args:
            limit: 返回数量上限
        """
        stmt = (
            select(BotModel.id, BotModel.name, BotModel.owner_user_id)
            .where(
                BotModel.owner_user_id.is_not(None),
                BotModel.owner_user_id.not_in(select(UserModel.id)),
            )
            .order_by(BotModel.created_at.asc())
            .limit(limit)
        )
        rows = (await self._session.execute(stmt)).all()
        return [(bot_id, name, owner) for bot_id, name, owner in rows]

    async def insert_legacy_bot(self, values: Dict[str, Any]) -> bool:
        """写入存量 Bot 记录

        Args:
            values: 字段键值对
        """
        stmt = (
            pg_insert(BotModel)
            .values(**values)
            .on_conflict_do_nothing(index_elements=["a2a_server_id"])
        )
        result = await self._session.execute(stmt)
        await self._session.flush()
        return bool(result.rowcount)

    async def insert_legacy_version(self, values: Dict[str, Any]) -> bool:
        """写入存量 Bot 版本记录

        Args:
            values: 字段键值对
        """
        stmt = (
            pg_insert(BotVersionModel)
            .values(**values)
            .on_conflict_do_nothing(index_elements=["bot_id", "version_no"])
        )
        result = await self._session.execute(stmt)
        await self._session.flush()
        return bool(result.rowcount)

    async def get_version(self, version_id: str) -> Optional[BotVersionSnapshot]:
        """查询版本

        Args:
            version_id: 版本 ID
        """
        model = await self._session.get(BotVersionModel, version_id)
        if model is None:
            return None
        return self._to_snapshot(model)

    async def create_bot(self, values: Dict[str, Any]) -> None:
        """创建 Bot

        Args:
            values: 字段键值对
        """
        self._session.add(BotModel(**values))
        await self._session.flush()

    async def create_version(self, values: Dict[str, Any]) -> None:
        """创建版本

        Args:
            values: 字段键值对
        """
        self._session.add(BotVersionModel(**values))
        await self._session.flush()

    async def set_active_version(self, bot_id: str, version_id: str) -> None:
        """设置当前生效版本

        Args:
            bot_id: Bot ID
            version_id: 版本 ID
        """
        bot = await self._session.get(BotModel, bot_id)
        if bot is None:
            return
        bot.active_version_id = version_id
        await self._session.flush()

    async def add_session_member(
            self,
            session_id: str,
            bot_id: str,
            bot_version_id: Optional[str],
            role: str = "member",
            added_by: Optional[str] = None,
    ) -> bool:
        """添加会话成员

        Args:
            session_id: 会话 ID
            bot_id: Bot ID
            bot_version_id: 参数
            role: 参数
            added_by: 参数
        """
        stmt = (
            pg_insert(SessionBotMemberModel)
            .values(
                id=str(uuid.uuid4()),
                session_id=session_id,
                bot_id=bot_id,
                bot_version_id=bot_version_id,
                role=role,
                status="active",
                added_by=added_by,
            )
            .on_conflict_do_nothing(index_elements=["session_id", "bot_id"])
        )
        result = await self._session.execute(stmt)
        await self._session.flush()
        return bool(result.rowcount)

    async def list_session_members(self, session_id: str) -> List[SessionBotMember]:
        """列出会话成员

        Args:
            session_id: 会话 ID
        """
        stmt = (
            select(SessionBotMemberModel)
            .where(SessionBotMemberModel.session_id == session_id)
            .order_by(SessionBotMemberModel.joined_at.asc(), SessionBotMemberModel.id.asc())
        )
        models = (await self._session.execute(stmt)).scalars().all()
        return [
            SessionBotMember(
                id=model.id,
                session_id=model.session_id,
                bot_id=model.bot_id,
                bot_version_id=model.bot_version_id,
                role=model.role,
                status=model.status,
                added_by=model.added_by,
                joined_at=model.joined_at,
            )
            for model in models
        ]

    async def remove_session_member(self, session_id: str, bot_id: str) -> bool:
        """移除会话成员

        Args:
            session_id: 会话 ID
            bot_id: Bot ID
        """
        result = await self._session.execute(
            delete(SessionBotMemberModel).where(
                SessionBotMemberModel.session_id == session_id,
                SessionBotMemberModel.bot_id == bot_id,
            )
        )
        await self._session.flush()
        return bool(result.rowcount)

    async def get_by_slug(self, slug: str) -> Optional[BotDescriptor]:
        """按 slug 查询Bot

        Args:
            slug: 唯一标识 slug
        """
        stmt = (
            select(BotModel, BotVersionModel)
            .outerjoin(BotVersionModel, BotVersionModel.id == BotModel.active_version_id)
            .where(BotModel.slug == slug)
        )
        row = (await self._session.execute(stmt)).first()
        return self._to_descriptor(row[0], row[1]) if row else None

    async def update_bot(self, bot_id: str, values: Dict[str, Any]) -> bool:
        """更新 Bot

        Args:
            bot_id: Bot ID
            values: 字段键值对
        """
        bot = await self._session.get(BotModel, bot_id)
        if bot is None:
            return False
        for field, value in values.items():
            setattr(bot, field, value)
        await self._session.flush()
        return True

    async def list_versions(self, bot_id: str) -> List[BotVersionSnapshot]:
        """列出版本

        Args:
            bot_id: Bot ID
        """
        stmt = (
            select(BotVersionModel)
            .where(BotVersionModel.bot_id == bot_id)
            .order_by(BotVersionModel.version_no.desc())
        )
        models = (await self._session.execute(stmt)).scalars().all()
        return [self._to_snapshot(model) for model in models]

    async def create_version_locked(
            self,
            bot_id: str,
            values: Dict[str, Any],
    ) -> Optional[BotVersionSnapshot]:
        """在锁内创建版本

        Args:
            bot_id: Bot ID
            values: 字段键值对
        """
        locked = await self._session.execute(
            select(BotModel.id).where(BotModel.id == bot_id).with_for_update()
        )
        if locked.scalar_one_or_none() is None:
            return None
        max_no = await self._session.execute(
            select(func.max(BotVersionModel.version_no)).where(
                BotVersionModel.bot_id == bot_id
            )
        )
        version_no = (max_no.scalar() or 0) + 1
        model = BotVersionModel(**values, bot_id=bot_id, version_no=version_no)
        self._session.add(model)
        await self._session.flush()
        return self._to_snapshot(model)

    async def update_version_config(
            self,
            version_id: str,
            config: Dict[str, Any],
            card_json: Optional[Dict[str, Any]] = None,
    ) -> bool:
        """更新版本配置

        Args:
            version_id: 版本 ID
            config: 参数
            card_json: 参数
        """
        model = await self._session.get(BotVersionModel, version_id)
        if model is None:
            return False
        model.config = config
        if card_json is not None:
            model.card_json = card_json
        await self._session.flush()
        return True

    async def publish_version(
            self,
            version_id: str,
            publisher: str,
            published_at: datetime,
    ) -> bool:
        """发布版本

        Args:
            version_id: 版本 ID
            publisher: 参数
            published_at: 参数
        """
        model = await self._session.get(BotVersionModel, version_id)
        if model is None:
            return False
        model.status = "published"
        model.published_by = publisher
        model.published_at = published_at
        await self._session.flush()
        return True

    async def add_grant(self, values: Dict[str, Any]) -> bool:
        """新增授权记录

        Args:
            values: 字段键值对
        """
        stmt = (
            pg_insert(BotAclModel)
            .values(id=str(uuid.uuid4()), **values)
            .on_conflict_do_nothing(
                index_elements=["bot_id", "subject_type", "subject_id", "permission"],
            )
        )
        result = await self._session.execute(stmt)
        await self._session.flush()
        return bool(result.rowcount)

    async def delete_grant(
            self,
            bot_id: str,
            subject_type: str,
            subject_id: str,
            permission: str,
    ) -> bool:
        """删除授权记录

        Args:
            bot_id: Bot ID
            subject_type: 参数
            subject_id: 参数
            permission: 参数
        """
        result = await self._session.execute(
            delete(BotAclModel).where(
                BotAclModel.bot_id == bot_id,
                BotAclModel.subject_type == subject_type,
                BotAclModel.subject_id == subject_id,
                BotAclModel.permission == permission,
            )
        )
        await self._session.flush()
        return bool(result.rowcount)

    @staticmethod
    def _to_snapshot(model: BotVersionModel) -> BotVersionSnapshot:
        """ORM 版本模型转换为不可变快照投影"""
        return BotVersionSnapshot(
            id=model.id,
            bot_id=model.bot_id,
            version_no=model.version_no,
            status=model.status,
            config=model.config or {},
            card_json=model.card_json or {},
            rollout_percent=model.rollout_percent,
            created_by=model.created_by or "",
            published_by=model.published_by,
            published_at=model.published_at,
            created_at=model.created_at,
        )

    @staticmethod
    def _to_descriptor(
            bot: BotModel,
            version: Optional[BotVersionModel],
    ) -> BotDescriptor:
        """ORM 模型转换为目录投影"""
        return BotDescriptor(
            id=bot.id,
            slug=bot.slug,
            name=bot.name,
            description=bot.description or "",
            avatar_url=bot.avatar_url,
            owner_user_id=bot.owner_user_id,
            transport=BotTransport(bot.transport),
            a2a_server_id=bot.a2a_server_id,
            visibility=BotVisibility(bot.visibility),
            status=BotStatus(bot.status),
            active_version_id=bot.active_version_id,
            capabilities=bot.capabilities or {},
            metadata=bot.metadata_ or {},
            version_no=version.version_no if version else None,
            version_status=version.status if version else None,
            created_at=bot.created_at,
            updated_at=bot.updated_at,
        )
