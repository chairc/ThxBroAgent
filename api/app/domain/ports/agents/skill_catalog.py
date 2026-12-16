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

"""技能目录端口

技能沉淀工具（`SkillAuthoringTool`）只依赖本协议，不引用应用层服务实现。
"""
from typing import Optional, Protocol, Tuple


class SkillCatalog(Protocol):
    """个人技能目录能力"""

    async def build_skill_index(self, user_id: str) -> Optional[str]:
        """构建个人技能索引

        Args:
            user_id: 用户 ID

        Returns:
            索引文本；无技能时返回 None
        """
        ...

    async def save_skill(
            self,
            user_id: str,
            name: str,
            description: str,
            content: str,
            source_session_id: str = "",
    ) -> Tuple[bool, str]:
        """保存个人技能

        Args:
            user_id: 用户 ID
            name: 技能名
            description: 技能描述
            content: 技能正文
            source_session_id: 来源会话 ID

        Returns:
            (是否成功, 提示信息)
        """
        ...
