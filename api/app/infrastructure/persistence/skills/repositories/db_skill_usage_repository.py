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

"""技能使用记录Postgres仓储实现(C4效果回流)

说明: 写入经uow事务; 统计为GROUP BY聚合(数据量=技能调用量, 无需汇总表)。
"""
import logging
from typing import List

from sqlalchemy import Integer, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.skills.models.skill_usage import SkillUsage
from app.domain.skills.repositories.skill_usage_repository import ISkillUsageRepository, SkillUsageStat
from app.infrastructure.persistence.skills.models.skill_usage import SkillUsageModel

logger = logging.getLogger(__name__)


class DBSkillUsageRepository(ISkillUsageRepository):
    """基于Postgres的技能使用记录仓储"""

    def __init__(self, db_session: AsyncSession):
        self.db_session = db_session

    async def save(self, usage: SkillUsage) -> None:
        """保存技能使用记录

        Args:
            usage: 参数
        """
        self.db_session.add(SkillUsageModel(
            id=usage.id,
            skill_name=usage.skill_name[:64],
            skill_id=(usage.skill_id or "")[:36],
            version_id=(usage.version_id or "")[:36],
            session_id=usage.session_id[:255],
            user_id=(usage.user_id or "")[:64],
            matched_query=(usage.matched_query or "")[:255],
            tool_success=usage.tool_success,
            session_done=usage.session_done,
        ))

    async def mark_session_outcome(self, session_id: str, done: bool) -> int:
        """标记会话结果

        Args:
            session_id: 会话 ID
            done: 参数
        """
        result = await self.db_session.execute(
            update(SkillUsageModel)
            .where(SkillUsageModel.session_id == session_id)
            .values(session_done=done)
        )
        return int(result.rowcount or 0)

    async def list_stats(self, limit: int = 20) -> List[SkillUsageStat]:
        """列出统计信息

        Args:
            limit: 返回数量上限
        """
        stmt = (
            select(
                SkillUsageModel.skill_name,
                func.count().label("uses"),
                # boolean无到double precision的转换, 先转int再求均值(PG avg(int)->numeric)
                func.avg(func.cast(SkillUsageModel.tool_success, Integer)).label("tool_success_rate"),
                func.avg(func.cast(SkillUsageModel.session_done, Integer)).label("session_done_rate"),
            )
            .group_by(SkillUsageModel.skill_name)
            .order_by(func.count().desc())
            .limit(limit)
        )
        result = await self.db_session.execute(stmt)
        return [
            SkillUsageStat(
                skill_name=row.skill_name,
                uses=int(row.uses),
                tool_success_rate=float(row.tool_success_rate or 0.0),
                session_done_rate=float(row.session_done_rate or 0.0),
            )
            for row in result.all()
        ]
