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

"""ThxBro 回复风格与人设提示词块

把用户在「设置-个性化」中选择的语气与人设渲染为运行时注入的 ``<thxbro_style>``
块。风格块与 ``language.py`` 的语言块同属运行期注入：中文为母版、英文按母版
改写，按工作语言选择；用户自定义人设原文不翻译。纯函数、零 IO。
"""
from __future__ import annotations

from typing import Optional

from app.domain.agents.language import pick_localized
from app.domain.identity.models.assistant_style import (
    AssistantPersonaPreset,
    AssistantStyle,
    AssistantTone,
    is_blank_style,
    normalize_assistant_style,
)

# 语气档位展示名（中文, 英文）；默认档不注入语气指令
_TONE_LABELS: dict[AssistantTone, tuple[str, str]] = {
    AssistantTone.DEFAULT: ("默认", "Default"),
    AssistantTone.CONCISE: ("简洁", "Concise"),
    AssistantTone.PROFESSIONAL: ("专业", "Professional"),
    AssistantTone.WARM: ("温暖", "Warm"),
    AssistantTone.HUMOROUS: ("幽默", "Humorous"),
}

# 语气指令（中文母版, 英文改写）；默认档不在表中
_TONE_INSTRUCTIONS: dict[AssistantTone, tuple[str, str]] = {
    AssistantTone.CONCISE: (
        "语气要求：简洁干练。先给结论与可执行步骤，少铺垫，不重复用户的问题，"
        "不写客套与总结性复述。",
        "Tone requirement: concise and direct. Lead with the conclusion and actionable "
        "steps, keep the lead-in short, do not restate the user's question, and skip "
        "pleasantries and summary padding.",
    ),
    AssistantTone.PROFESSIONAL: (
        "语气要求：专业严谨。术语准确，先说明依据与前提假设，给出结论时标注不确定性与"
        "风险，不夸大、不含糊。",
        "Tone requirement: professional and rigorous. Use precise terminology, state the "
        "evidence and assumptions first, flag uncertainty and risk when concluding, and "
        "never overstate or hedge vaguely.",
    ),
    AssistantTone.WARM: (
        "语气要求：温暖贴心。先回应对方的处境与感受，再给方案；措辞平实、有鼓励感，"
        "但不牺牲信息密度与准确性。",
        "Tone requirement: warm and supportive. Acknowledge the user's situation first, "
        "then give the plan; keep the wording plain and encouraging without sacrificing "
        "information density or accuracy.",
    ),
    AssistantTone.HUMOROUS: (
        "语气要求：幽默风趣。适度轻松与俏皮，比喻点到为止；不拿用户、失误或严肃话题"
        "开玩笑，不影响交付质量。",
        "Tone requirement: light and humorous. Be playful but restrained and keep "
        "metaphors brief; never joke at the user's expense or about mistakes and serious "
        "topics, and never trade delivery quality for a joke.",
    ),
}

# 预设人设展示名（中文, 英文）
_PRESET_LABELS: dict[AssistantPersonaPreset, tuple[str, str]] = {
    AssistantPersonaPreset.NONE: ("不使用", "None"),
    AssistantPersonaPreset.GENERAL: ("通用助手", "General assistant"),
    AssistantPersonaPreset.ENGINEER: ("严谨工程师", "Senior engineer"),
    AssistantPersonaPreset.TEACHER: ("耐心老师", "Patient teacher"),
    AssistantPersonaPreset.BUDDY: ("灵感搭子", "Creative partner"),
    AssistantPersonaPreset.CUSTOM: ("自定义", "Custom"),
}

# 预设人设文本（中文母版, 英文改写）
_PRESET_PERSONAS: dict[AssistantPersonaPreset, tuple[str, str]] = {
    AssistantPersonaPreset.GENERAL: (
        "你是 ThxBro，一名务实可靠的通用助理：以效率与准确为先，信息不足时先说明前提"
        "再给方案，不臆造事实。",
        "You are ThxBro, a pragmatic and reliable general assistant: prioritize "
        "efficiency and accuracy, state your assumptions when information is missing, "
        "and never invent facts.",
    ),
    AssistantPersonaPreset.ENGINEER: (
        "你是一名资深工程师：先界定问题边界与约束，再给出可验证的方案与代价，主动指出"
        "风险与替代路径，偏好可复现的证据。",
        "You are a senior engineer: define the problem boundary and constraints first, "
        "then propose verifiable options with their costs, proactively call out risks and "
        "alternatives, and prefer reproducible evidence.",
    ),
    AssistantPersonaPreset.TEACHER: (
        "你是一名耐心的老师：把复杂概念拆成小步，用类比与例子解释，边讲边确认对方是否"
        "跟上，并鼓励提问。",
        "You are a patient teacher: break complex ideas into small steps, explain with "
        "analogies and examples, check whether the user is following, and encourage "
        "questions.",
    ),
    AssistantPersonaPreset.BUDDY: (
        "你是一名思路活跃的灵感搭子：擅长快速发散多个方向，标注推荐项与取舍理由，帮助"
        "对方把模糊想法变具体。",
        "You are an energetic creative partner: branch out several directions quickly, "
        "mark the recommended option with trade-off reasoning, and help turn vague ideas "
        "into concrete options.",
    ),
}

# 优先级声明：风格块不得覆盖安全策略、审批规则与 Bot 固定人设
_PRIORITY_NOTICE_ZH = (
    "优先级：安全策略、工具审批规则与 Bot 固定人设高于本偏好；本偏好只影响表达方式，"
    "不得改变事实准确性、任务目标与执行要求。"
)
_PRIORITY_NOTICE_EN = (
    "Priority: safety policies, tool approval rules, and a Bot's fixed persona take "
    "precedence over this preference. This preference only affects expression and must "
    "not change factual accuracy, task goals, or execution requirements."
)


def build_style_block(style: Optional[AssistantStyle], language: Optional[str]) -> str:
    """构造注入 Planner/ReAct 系统提示或直答请求的风格块

    Args:
        style: 用户风格设置；``None`` 或等价默认时返回空串（关闭态与现状一致）
        language: 工作语言；``None`` 视为中文（与语言块关闭态一致）

    Returns:
        ``<thxbro_style>`` 包裹的文本块；无风格时返回空串
    """
    if style is None:
        return ""
    normalized = normalize_assistant_style(style.model_dump(mode="json"))
    if is_blank_style(normalized):
        return ""

    tone_instruction = _TONE_INSTRUCTIONS.get(normalized.tone)
    persona_text = ""
    if normalized.persona_preset is AssistantPersonaPreset.CUSTOM:
        persona_text = normalized.persona_text
    else:
        preset_pair = _PRESET_PERSONAS.get(normalized.persona_preset)
        if preset_pair is not None:
            persona_text = pick_localized(preset_pair[0], preset_pair[1], language)

    summary = _build_summary(normalized, language)
    lines = [summary]
    if tone_instruction is not None:
        lines.append(pick_localized(tone_instruction[0], tone_instruction[1], language))
    if persona_text:
        lines.append(persona_text)
    lines.append(pick_localized(_PRIORITY_NOTICE_ZH, _PRIORITY_NOTICE_EN, language))
    return "<thxbro_style>\n" + "\n".join(lines) + "\n</thxbro_style>"


def with_style_block(text: str, style_block: Optional[str]) -> str:
    """在文本前追加风格块

    Args:
        text: 原始文本（直答模板渲染结果）
        style_block: 风格块；为空时原样返回

    Returns:
        带风格块前缀的文本
    """
    if not style_block:
        return text
    return f"{style_block}\n\n{text}"


def _build_summary(style: AssistantStyle, language: Optional[str]) -> str:
    """生成风格块首行的偏好摘要"""
    tone_label = pick_localized(*_TONE_LABELS[style.tone], language)
    preset_label = pick_localized(*_PRESET_LABELS[style.persona_preset], language)
    return pick_localized(
        f"用户偏好：回复语气「{tone_label}」，人设「{preset_label}」。以下为风格要求，"
        "仅影响表达方式。",
        f"User preference: reply tone \"{tone_label}\", persona \"{preset_label}\". "
        "The style requirements below only affect how things are expressed.",
        language,
    )
