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

"""技能沉淀工具包 - Agent 会话内保存可复用方法

设计思路:
1. 工具为会话级实例, 构造时绑定 user_id + 当前会话 id, 读写范围服务端硬过滤
2. skill_save 沉淀侧即时规范校验(agentskills.io 标准), 校验失败返回原因供 Agent 修正
3. 索引/指南消费: build_skill_index 供 Flow 注入技能索引, 指南经
   SkillCatalogService.get_skill_guide 按名加载
"""
import logging
from typing import TYPE_CHECKING, Optional

from app.domain.agents.language import active_language, pick_localized
from app.domain.agents.models.tool_result import ToolResult
from app.domain.agents.tools.base import BaseTool, tool

if TYPE_CHECKING:
    from app.domain.ports.agents.skill_catalog import SkillCatalog

logger = logging.getLogger(__name__)


class SkillAuthoringTool(BaseTool):
    """技能沉淀工具包: 提供会话内技能保存能力"""
    name: str = "skill_authoring"

    def __init__(
            self,
            skill_service: Optional["SkillCatalog"] = None,
            user_id: str = "",
            current_session_id: str = "",
    ) -> None:
        super().__init__()
        self._skill_service = skill_service
        self._user_id = user_id
        self._current_session_id = current_session_id

    async def get_skill_index(self) -> Optional[str]:
        """返回个人技能索引文本, 供 Flow 首次调用前注入系统提示"""
        if not self._skill_service or not self._user_id:
            return None
        try:
            return await self._skill_service.build_skill_index(self._user_id)
        except Exception as e:
            logger.warning(f"Failed to build skill index (fallback to not injecting): {e}")
            return None

    @tool(
        name="skill_save",
        description=(
            "将可复用的任务方法保存为技能, 跨会话生效。"
            "适用场景: 用户明确要求沉淀方法, 或完成了一类可能重复出现的任务且其做法"
            "值得复用(如固定格式的报表生成流程、特定系统的操作步骤)。"
            "content须为完整操作指南(Markdown, 含步骤/命令/注意事项), "
            "后续会话Agent可按名称加载该指南复用。"
        ),
        parameters={
            "name": {
                "type": "string",
                "description": "技能名(小写字母/数字/连字符,≤64字符, 如monthly-report-gen)",
            },
            "description": {
                "type": "string",
                "description": "一句话描述(≤60字符, 说明何时使用该技能, 供路由匹配)",
            },
            "content": {
                "type": "string",
                "description": "技能正文(Markdown操作指南: 目标/前置条件/步骤/注意事项)",
            },
        },
        required=["name", "description", "content"],
    )
    async def skill_save(self, name: str, description: str, content: str) -> ToolResult:
        """保存一条个人技能

        Args:
            name: 技能名
            description: 技能描述
            content: 技能正文

        Returns:
            ToolResult: 保存结果
        """
        if not self._skill_service or not self._user_id:
            return ToolResult(success=False, message=pick_localized(
                "技能服务未启用,无法保存",
                "The skill service is disabled; cannot save",
                active_language(),
            ))
        if not name or not name.strip():
            return ToolResult(success=False, message=pick_localized(
                "技能名不能为空", "Skill name cannot be empty", active_language(),
            ))

        created, message = await self._skill_service.save_skill(
            user_id=self._user_id,
            name=name,
            description=description,
            content=content,
            source_session_id=self._current_session_id,
        )
        return ToolResult(success=created, message=message)
