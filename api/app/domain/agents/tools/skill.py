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

"""SkillTool - Agent可调用的技能工具，提供技能列表、匹配、指南获取能力

工具说明:
- list_skills: 列出所有可用技能，仅在需要了解系统全部能力时调用
- match_skills: 根据任务描述智能匹配技能，不确定用哪个时调用
- get_skill_guide: 获取技能详细操作指南，仅当系统未自动注入指南时调用
  (若注入 skill_guide_provider 则个人技能同名优先——用户沉淀
   贴近自身工作流; Agent无需区分技能来源, 按名称加载即可)
"""
import logging
from typing import Awaitable, Callable, Optional

from app.domain.agents.language import active_language, pick_localized
from app.domain.agents.models.tool_result import ToolResult
from app.domain.skills.services.skill_service import SkillService
from app.domain.agents.tools.base import BaseTool, tool

logger = logging.getLogger(__name__)


class SkillTool(BaseTool):
    """技能工具集 - 桥接SkillService与Agent工具调用协议"""

    name: str = "skill"

    def __init__(
            self,
            skill_service: SkillService,
            skill_guide_provider: Optional[Callable[[str], Awaitable[Optional[str]]]] = None,
    ) -> None:
        """构造函数，完成工具集初始化

        Args:
            skill_service: 系统技能服务
            skill_guide_provider: 个人技能指南加载函数(按技能名返回正文,
                None=无个人技能; 同名时优先于系统技能)
        """
        super().__init__()
        self._skill_service = skill_service
        self._skill_guide_provider = skill_guide_provider

    @tool(
        name="list_skills",
        description="列出所有可用的专业技能。仅在需要了解系统全部能力时调用，不要每次任务都调用。",
        parameters={},
        required=[],
    )
    async def list_skills(self) -> ToolResult:
        """列出可用技能

        Returns:
            ToolResult: 技能列表
        """
        try:
            skills = await self._skill_service.list_skills()
            if not skills:
                return ToolResult(success=True, message=pick_localized(
                    "当前无可用技能", "No skills are available", active_language(),
                ), data=[])
            skill_list = [s.to_dict_for_prompt(lightweight=True) for s in skills]
            return ToolResult(success=True, data=skill_list)
        except Exception as e:
            logger.error(f"Failed to list skills: {str(e)}")
            return ToolResult(success=False, message=pick_localized(
                f"列出技能失败: {str(e)}",
                f"Failed to list skills: {str(e)}",
                active_language(),
            ))

    @tool(
        name="match_skills",
        description="根据任务描述智能匹配最相关的技能，返回匹配评分和原因。当不确定应使用哪个技能时调用此工具。",
        parameters={
            "query": {"type": "string", "description": "任务描述或查询内容，用于匹配相关技能"},
            "top_n": {"type": "integer", "description": "返回的最大匹配数量，默认3"},
        },
        required=["query"],
    )
    async def match_skills(self, query: str, top_n: int = 3) -> ToolResult:
        """按查询匹配技能

        Args:
            query: 查询文本
            top_n: 返回数量

        Returns:
            ToolResult: 匹配到的技能
        """
        try:
            # C3查询扩展(L1): 同义原词并入匹配查询(SkillMatcher为包含匹配,
            # 扩展词自然参与五维加权; 内置词典, 零LLM成本)
            from app.domain.agents.retrieval import expand_query_words

            extra_words = expand_query_words(query)
            effective_query = f"{query} {' '.join(extra_words)}".strip() if extra_words else query
            matches = await self._skill_service.match_skills(effective_query, top_n)
            if not matches:
                return ToolResult(success=True, message=pick_localized(
                    "未匹配到相关技能", "No matching skills found", active_language(),
                ), data=[])
            result = [{
                "name": m.skill.name,
                "description": m.skill.description,
                "category": m.skill.category,
                "score": round(m.score, 2),
                "match_reason": m.match_reason,
                "matched_keywords": m.matched_keywords,
            } for m in matches]
            return ToolResult(success=True, data=result)
        except Exception as e:
            logger.error(f"Failed to match skills: {str(e)}")
            return ToolResult(success=False, message=pick_localized(
                f"匹配技能失败: {str(e)}",
                f"Failed to match skills: {str(e)}",
                active_language(),
            ))

    @tool(
        name="get_skill_guide",
        description="获取指定技能的详细操作指南(SKILL.md正文)。仅在需要具体操作步骤时调用。",
        parameters={
            "skill_name": {"type": "string", "description": "技能名称，如pdf、docx、xlsx、pptx等"},
        },
        required=["skill_name"],
    )
    async def get_skill_guide(self, skill_name: str) -> ToolResult:
        """获取指定技能的使用指南

        Args:
            skill_name: 技能名

        Returns:
            ToolResult: 技能指南
        """
        try:
            # 个人技能同名优先; provider内部异常降级None回退系统技能
            if self._skill_guide_provider is not None:
                try:
                    user_guide = await self._skill_guide_provider(skill_name)
                except Exception as e:
                    logger.warning(f"Failed to load personal skill guide (fallback to system skill): {skill_name}, {e}")
                    user_guide = None
                if user_guide:
                    return ToolResult(success=True, data={"skill_name": skill_name, "guide": user_guide})
            content = await self._skill_service.get_skill_guide(skill_name)
            if content is None:
                return ToolResult(success=False, message=pick_localized(
                    f"技能[{skill_name}]不存在",
                    f"Skill [{skill_name}] does not exist",
                    active_language(),
                ))
            return ToolResult(success=True, data={"skill_name": skill_name, "guide": content})
        except Exception as e:
            logger.error(f"Failed to get skill guide [{skill_name}]: {str(e)}")
            return ToolResult(success=False, message=pick_localized(
                f"获取技能指南失败: {str(e)}",
                f"Failed to get the skill guide: {str(e)}",
                active_language(),
            ))

    def record_skill_usage(self, session_id: str, skill_name: str, task_context: str = "", success: bool = True) -> None:
        """记录技能使用历史

        Args:
            session_id: 会话 ID
            skill_name: 技能名
            task_context: 任务上下文
            success: 是否成功
        """
        self._skill_service.record_usage(session_id, skill_name, task_context, success)

    def get_recent_skills(self, session_id: str, limit: int = 3) -> list:
        """获取会话最近使用的技能

        Args:
            session_id: 会话 ID
            limit: 返回数量

        Returns:
            list: 最近使用的技能
        """
        return self._skill_service.get_recent_skills(session_id, limit)
