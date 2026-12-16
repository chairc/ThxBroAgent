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
from typing import Dict, List, Tuple

from sqlalchemy import Integer, func, select

from app.domain.skills.models.skill_catalog import (
    SkillStats,
)
from app.infrastructure.persistence.skills.models.skill_catalog import (
    SkillUserStateModel,
)
from app.infrastructure.persistence.skills.models.skill_usage import SkillUsageModel




class SkillCatalogStatsMixin:
    """技能目录仓储的 catalog stats职责。"""

    async def _usage_map(self, skill_ids: List[str]) -> Dict[str, SkillStats]:
        if not skill_ids:
            return {}
        rows = (await self.db_session.execute(
            select(
                SkillUsageModel.skill_id,
                func.count().label("uses"),
                func.avg(func.cast(SkillUsageModel.tool_success, Integer)).label("tool_success_rate"),
                func.avg(func.cast(SkillUsageModel.session_done, Integer)).label("session_done_rate"),
            )
            .where(SkillUsageModel.skill_id.in_(skill_ids))
            .group_by(SkillUsageModel.skill_id)
        )).all()
        return {
            row.skill_id: SkillStats(
                uses=int(row.uses or 0),
                tool_success_rate=float(row.tool_success_rate or 0.0),
                session_done_rate=float(row.session_done_rate or 0.0),
            )
            for row in rows
        }

    async def _state_counts(self, skill_ids: List[str]) -> Tuple[Dict[str, int], Dict[str, int]]:
        if not skill_ids:
            return {}, {}
        installs = {
            row.skill_id: int(row.c)
            for row in (await self.db_session.execute(
                select(SkillUserStateModel.skill_id, func.count().label("c"))
                .where(SkillUserStateModel.skill_id.in_(skill_ids), SkillUserStateModel.installed.is_(True))
                .group_by(SkillUserStateModel.skill_id)
            )).all()
        }
        favorites = {
            row.skill_id: int(row.c)
            for row in (await self.db_session.execute(
                select(SkillUserStateModel.skill_id, func.count().label("c"))
                .where(SkillUserStateModel.skill_id.in_(skill_ids), SkillUserStateModel.favorite.is_(True))
                .group_by(SkillUserStateModel.skill_id)
            )).all()
        }
        return installs, favorites

    async def get_stats(self, skill_ids: List[str]) -> Dict[str, SkillStats]:
        """读取统计信息

        Args:
            skill_ids: 参数
        """
        usage = await self._usage_map(skill_ids)
        installs, favorites = await self._state_counts(skill_ids)
        out: Dict[str, SkillStats] = {}
        for sid in skill_ids:
            stat = usage.get(sid) or SkillStats()
            stat.installs = installs.get(sid, 0)
            stat.favorites = favorites.get(sid, 0)
            out[sid] = stat
        return out

    async def usage_stats_by_skill_id(self, limit: int = 50) -> List[Tuple[str, SkillStats]]:
        """按技能统计使用情况

        Args:
            limit: 返回数量上限
        """
        rows = (await self.db_session.execute(
            select(
                SkillUsageModel.skill_id,
                func.count().label("uses"),
                func.avg(func.cast(SkillUsageModel.tool_success, Integer)).label("tool_success_rate"),
                func.avg(func.cast(SkillUsageModel.session_done, Integer)).label("session_done_rate"),
            )
            .where(SkillUsageModel.skill_id != "")
            .group_by(SkillUsageModel.skill_id)
            .order_by(func.count().desc())
            .limit(limit)
        )).all()
        return [
            (row.skill_id, SkillStats(
                uses=int(row.uses or 0),
                tool_success_rate=float(row.tool_success_rate or 0.0),
                session_done_rate=float(row.session_done_rate or 0.0),
            ))
            for row in rows
        ]

