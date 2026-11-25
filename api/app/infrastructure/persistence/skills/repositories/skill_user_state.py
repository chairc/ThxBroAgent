#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""技能中心Postgres仓储实现

说明:
- 统一技能/版本/资源/用户状态存储, 版本不可变
- 列表默认排除 archived; 个人技能通过 owner_user_id 过滤
- 统计按稳定 skill_id 聚合, 兼容旧 skill_usages 记录
"""
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.domain.skills.models.skill_catalog import (
    SkillUserState,
)
from app.infrastructure.persistence.skills.models.skill_catalog import (
    SkillUserStateModel,
)


from app.infrastructure.persistence.skills.repositories.skill_catalog_mapping import (
    _row_to_state,
)


class SkillUserStateMixin:
    """技能目录仓储的 user state职责。"""

    async def get_state(self, user_id: str, skill_id: str) -> Optional[SkillUserState]:
        """读取状态记录

        Args:
            user_id: 用户 ID
            skill_id: 技能 ID
        """
        row = (await self.db_session.execute(
            select(SkillUserStateModel).where(
                SkillUserStateModel.user_id == user_id,
                SkillUserStateModel.skill_id == skill_id,
            ).limit(1)
        )).scalar_one_or_none()
        return _row_to_state(row) if row else None

    async def list_states(self, user_id: str) -> List[SkillUserState]:
        """列出状态记录

        Args:
            user_id: 用户 ID
        """
        rows = (await self.db_session.execute(
            select(SkillUserStateModel).where(SkillUserStateModel.user_id == user_id)
        )).scalars().all()
        return [_row_to_state(r) for r in rows]

    async def set_state(
            self,
            user_id: str,
            skill_id: str,
            *,
            installed: Optional[bool] = None,
            enabled: Optional[bool] = None,
            favorite: Optional[bool] = None,
    ) -> SkillUserState:
        """写入状态记录

        Args:
            user_id: 用户 ID
            skill_id: 技能 ID
            installed: 参数
            enabled: 是否启用
            favorite: 参数
        """
        now = datetime.now()
        existing = await self.get_state(user_id, skill_id)
        values: Dict[str, Any] = {"updated_at": now}
        if installed is not None:
            values["installed"] = installed
            if installed:
                values["installed_at"] = (existing.installed_at if existing and existing.installed else None) or now
        if enabled is not None:
            values["enabled"] = enabled
        if favorite is not None:
            values["favorite"] = favorite
            if favorite:
                values["favorited_at"] = (existing.favorited_at if existing and existing.favorite else None) or now
        if existing is None:
            values.update({
                "id": str(uuid.uuid4()),
                "user_id": user_id,
                "skill_id": skill_id,
                "installed": installed or False,
                "enabled": True if enabled is None else enabled,
                "favorite": favorite or False,
                "installed_at": now if installed else None,
                "favorited_at": now if favorite else None,
                "updated_at": now,
            })
            self.db_session.add(SkillUserStateModel(**values))
        else:
            stmt = (
                pg_insert(SkillUserStateModel)
                .values(
                    id=str(uuid.uuid4()), user_id=user_id, skill_id=skill_id,
                    installed=values.get("installed", existing.installed),
                    enabled=values.get("enabled", existing.enabled),
                    favorite=values.get("favorite", existing.favorite),
                    installed_at=values.get("installed_at", existing.installed_at),
                    favorited_at=values.get("favorited_at", existing.favorited_at),
                    updated_at=now,
                )
                .on_conflict_do_update(
                    index_elements=["user_id", "skill_id"],
                    set_={
                        "installed": values.get("installed", existing.installed),
                        "enabled": values.get("enabled", existing.enabled),
                        "favorite": values.get("favorite", existing.favorite),
                        "installed_at": values.get("installed_at", existing.installed_at),
                        "favorited_at": values.get("favorited_at", existing.favorited_at),
                        "updated_at": now,
                    },
                )
            )
            await self.db_session.execute(stmt)
        await self.db_session.flush()
        state = await self.get_state(user_id, skill_id)
        return state or SkillUserState(user_id=user_id, skill_id=skill_id)

