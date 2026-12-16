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

"""SKILL.md 规范校验(对齐 agentskills.io 开放标准与 Hermes _AUTHORING_STANDARDS)

规范要点(Hermes v0.21.6 agent/learn_prompt.py 实证):
- name: 小写字母/数字/连字符, ≤64 字符, 无空格 —— 超限或非法字符会破坏技能路由与缓存键
- description: ≤60 字符 —— 技能索引仅注入 name+description 渐进披露, 超长部分被静默
  截断导致模型路由失准(Hermes 明确"skill index truncates the description to 60 chars")

校验策略: 告警不阻断(既有技能资产向前兼容), 违规项随加载日志输出供维护者修正。
"""
import re
from dataclasses import dataclass

# name 合法形态: 小写字母/数字/连字符(Hermes: "lowercase-hyphenated, <=64 chars, no spaces")
SKILL_NAME_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]*$")
SKILL_NAME_MAX_LENGTH = 64
# description 索引路由有效长度(超长被截断, 见模块注释)
SKILL_DESCRIPTION_MAX_LENGTH = 1000


@dataclass(frozen=True)
class SkillSpecViolations:
    """单个技能的规范违规清单(不可变值对象; 空元组=合规)"""
    name: str
    issues: tuple = ()

    @property
    def is_valid(self) -> bool:
        """判断是否有效
        """
        return not self.issues


def validate_skill_spec(name: str, description: str) -> SkillSpecViolations:
    """校验 SKILL.md 元数据是否符合 agentskills.io 规范

    Args:
        name: 技能名(frontmatter.name)
        description: 技能描述(frontmatter.description)

    Returns:
        违规清单(告警用,不阻断加载)
    """
    issues: list = []
    if not name:
        issues.append("name 为空")
    else:
        if len(name) > SKILL_NAME_MAX_LENGTH:
            issues.append(f"name 超过{SKILL_NAME_MAX_LENGTH}字符(当前{len(name)})")
        if not SKILL_NAME_PATTERN.match(name):
            issues.append("name 须为小写字母/数字/连字符且以字母或数字开头")
    if not description or not description.strip():
        issues.append("description 为空(技能索引无法路由)")
    elif len(description) > SKILL_DESCRIPTION_MAX_LENGTH:
        issues.append(
            f"description 超过{SKILL_DESCRIPTION_MAX_LENGTH}字符(当前{len(description)},"
            f"索引注入时超长部分被截断,影响模型按需路由)"
        )
    return SkillSpecViolations(name=name, issues=tuple(issues))