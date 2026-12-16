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
from typing import Any, Dict, List, Optional

from sqlalchemy import case, func, select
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
        model = SkillUserStateModel
        changes: Dict[str, Any] = {"updated_at": now}
        if enabled is not None:
            changes["enabled"] = enabled
        if installed is not None:
            changes["installed"] = installed
            if installed:
                changes["installed_at"] = case(
                    (model.installed, func.coalesce(model.installed_at, now)), else_=now,
                )
        if favorite is not None:
            changes["favorite"] = favorite
            if favorite:
                changes["favorited_at"] = case(
                    (model.favorite, func.coalesce(model.favorited_at, now)), else_=now,
                )

        # 同一条 upsert 处理首次创建和并发编辑。冲突时仅更新本次明确提交的列。
        stmt = pg_insert(model).values(
            id=str(uuid.uuid4()), user_id=user_id, skill_id=skill_id,
            installed=bool(installed), enabled=True if enabled is None else enabled,
            favorite=bool(favorite), installed_at=now if installed else None,
            favorited_at=now if favorite else None, updated_at=now,
        ).on_conflict_do_update(
            index_elements=[model.user_id, model.skill_id], set_=changes,
        ).returning(model)
        result = await self.db_session.execute(stmt.execution_options(populate_existing=True))
        return _row_to_state(result.scalar_one())

