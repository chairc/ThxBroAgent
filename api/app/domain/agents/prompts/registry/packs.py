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

"""提示词包登记

中文提示词是母版，英文提示词按中文逐段改写。Agent 按本次工作语言选择提示词包：
中文提问用中文包，其余语言用英文包（方言/小语种统一走英文包 + 语言块）。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from app.core.features import is_reply_language_enabled
from app.domain.agents.language import (
    DEFAULT_WORKING_LANGUAGE,
    normalize_language_code,
    resolve_working_language,
    with_language_block,
)
from app.domain.agents.prompts.zh import planner as planner_prompts
from app.domain.agents.prompts.zh import react as react_prompts
from app.domain.agents.prompts.zh import system as system_prompts
from app.domain.agents.prompts.en import planner as en_planner_prompts
from app.domain.agents.prompts.en import react as en_react_prompts
from app.domain.agents.prompts.en import system as en_system_prompts


@dataclass(frozen=True)
class PromptPack:
    """一套语言对应的提示词集合

    Attributes:
        language: 提示词包语言码
        system_core: 渲染核心系统提示词（Planner 使用）
        system_full: 渲染完整系统提示词（ReAct 使用）
        planner_system: 规划阶段系统提示词追加段
        react_system: 执行阶段系统提示词追加段
        create_plan: 创建计划模板
        update_plan: 更新计划模板
        execution: 步骤执行模板
        summarize: 最终交付总结模板
        direct_reply: 直答模板
        fragments_suffix: 公共片段后缀，``_ZH`` 或 ``_EN``
    """

    language: str
    system_core: Callable[[], str]
    system_full: Callable[[], str]
    planner_system: str
    react_system: str
    create_plan: str
    update_plan: str
    execution: str
    summarize: str
    direct_reply: str
    fragments_suffix: str


_ZH_PACK = PromptPack(
    language="zh",
    system_core=system_prompts.render_system_prompt_core,
    system_full=system_prompts.render_system_prompt_full,
    planner_system=planner_prompts.PLANNER_SYSTEM_PROMPT,
    react_system=react_prompts.REACT_SYSTEM_PROMPT,
    create_plan=planner_prompts.CREATE_PLAN_PROMPT,
    update_plan=planner_prompts.UPDATE_PLAN_PROMPT,
    execution=react_prompts.EXECUTION_PROMPT,
    summarize=react_prompts.SUMMARIZE_PROMPT,
    direct_reply=react_prompts.DIRECT_REPLY_PROMPT,
    fragments_suffix="_ZH",
)

# 已注册的提示词包：中文为母版，英文按中文逐段改写；未注册语言回退到缺省包
PROMPT_PACKS: dict[str, PromptPack] = {
    "zh": _ZH_PACK,
    "en": PromptPack(
        language="en",
        system_core=en_system_prompts.render_system_prompt_core,
        system_full=en_system_prompts.render_system_prompt_full,
        planner_system=en_planner_prompts.PLANNER_SYSTEM_PROMPT,
        react_system=en_react_prompts.REACT_SYSTEM_PROMPT,
        create_plan=en_planner_prompts.CREATE_PLAN_PROMPT,
        update_plan=en_planner_prompts.UPDATE_PLAN_PROMPT,
        execution=en_react_prompts.EXECUTION_PROMPT,
        summarize=en_react_prompts.SUMMARIZE_PROMPT,
        direct_reply=en_react_prompts.DIRECT_REPLY_PROMPT,
        fragments_suffix="_EN",
    ),
}

# 缺省包：非中文语言（含无法判定）统一使用英文提示词
FALLBACK_PACK = "en"


def get_prompt_pack(language: str | None) -> PromptPack:
    """按工作语言取提示词包

    Args:
        language: 工作语言（登记语言码 / ``auto`` / ``None``）

    Returns:
        中文包（``zh``）或英文包（其余语言，含无法判定）
    """
    code = normalize_language_code(language) or DEFAULT_WORKING_LANGUAGE
    return PROMPT_PACKS.get(code, PROMPT_PACKS[FALLBACK_PACK])


def localize_assistive_prompt(prompt: str, source_text: str | None) -> str:
    """为辅助生成类提示词追加语言块（记忆/例程/技能蒸馏）

    这些提示词没有会话上下文，语言按待处理文本判定；开关关闭时原样返回，
    保证关闭态与改造前逐字一致。

    Args:
        prompt: 原始提示词
        source_text: 待处理的对话/轨迹文本

    Returns:
        带语言块的提示词或原文
    """
    if not is_reply_language_enabled():
        return prompt
    return with_language_block(prompt, resolve_working_language(source_text))
