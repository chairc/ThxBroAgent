#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""技能使用记录仓储协议(C4效果回流)"""
from abc import ABC, abstractmethod
from typing import List

from app.domain.skills.models.skill_usage import SkillUsage


class SkillUsageStat:
    """技能使用统计行(管理端技能页展示)"""

    def __init__(self, skill_name: str, uses: int,
                 tool_success_rate: float, session_done_rate: float) -> None:
        self.skill_name = skill_name
        self.uses = uses
        self.tool_success_rate = tool_success_rate
        self.session_done_rate = session_done_rate


class ISkillUsageRepository(ABC):
    """技能使用记录仓储接口"""

    @abstractmethod
    async def save(self, usage: SkillUsage) -> None:
        """保存技能使用记录

        Args:
            usage: 参数
        """

    @abstractmethod
    async def mark_session_outcome(self, session_id: str, done: bool) -> int:
        """标记会话结果

        Args:
            session_id: 会话 ID
            done: 参数
        """

    @abstractmethod
    async def list_stats(self, limit: int = 20) -> List[SkillUsageStat]:
        """列出统计信息

        Args:
            limit: 返回数量上限
        """
