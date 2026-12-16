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

"""助理风格与人设领域模型

设置-个性化：把用户选择的回复语气与人设归一化为领域对象，供接口读写与运行时
提示词块构造共用。读取侧对缺失或非法值逐字段回落默认值，不抛错；写入侧另行
校验并拒绝非法输入。
"""
from __future__ import annotations

import re
from datetime import datetime
from enum import Enum
from typing import Any, Mapping, Optional

from pydantic import BaseModel, Field

# 自定义人设文本长度上限（字符数，按去空白后的原文计）
PERSONA_TEXT_MAX = 500

# 控制字符：写入侧拒绝，读取侧剥离
_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")


class AssistantTone(str, Enum):
    """ThxBro 回复语气档位"""

    DEFAULT = "default"
    CONCISE = "concise"
    PROFESSIONAL = "professional"
    WARM = "warm"
    HUMOROUS = "humorous"


class AssistantPersonaPreset(str, Enum):
    """ThxBro 人设预设"""

    NONE = "none"
    GENERAL = "general"
    ENGINEER = "engineer"
    TEACHER = "teacher"
    BUDDY = "buddy"
    CUSTOM = "custom"


class AssistantStyle(BaseModel):
    """用户助理风格设置

    Attributes:
        tone: 回复语气档位，默认 ``default``（不注入语气指令）
        persona_preset: 人设预设，``custom`` 时使用 ``persona_text``
        persona_text: 自定义人设原文，仅 ``custom`` 生效
        updated_at: 最近一次保存时间
    """

    tone: AssistantTone = Field(default=AssistantTone.DEFAULT)
    persona_preset: AssistantPersonaPreset = Field(default=AssistantPersonaPreset.NONE)
    persona_text: str = Field(default="")
    updated_at: Optional[datetime] = Field(default=None)

    def to_storage(self) -> dict[str, Any]:
        """转换为可写入 ``users.assistant_style`` 的 JSON 字典

        Returns:
            仅含基础类型的字典；``updated_at`` 为 ISO 字符串
        """
        return {
            "tone": self.tone.value,
            "persona_preset": self.persona_preset.value,
            "persona_text": self.persona_text,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


def sanitize_persona_text(raw: Any) -> str:
    """清洗自定义人设文本

    Args:
        raw: 任意输入值

    Returns:
        剥离控制字符并去除首尾空白后的文本；非字符串返回空串
    """
    if not isinstance(raw, str):
        return ""
    return _CONTROL_CHARS.sub("", raw).strip()


def normalize_assistant_style(raw: Optional[Mapping[str, Any]]) -> AssistantStyle:
    """把存储中的原始 JSON 归一化为风格设置

    逐字段回落默认值（未知语气/人设视为默认），自定义人设文本超长时截断，
    非 ``custom`` 预设忽略文本。用于读侧容错，不对非法值抛错。

    Args:
        raw: ``users.assistant_style`` 的原始内容

    Returns:
        归一化后的风格设置
    """
    data = dict(raw or {})
    try:
        tone = AssistantTone(str(data.get("tone") or "").strip().lower())
    except ValueError:
        tone = AssistantTone.DEFAULT
    try:
        preset = AssistantPersonaPreset(str(data.get("persona_preset") or "").strip().lower())
    except ValueError:
        preset = AssistantPersonaPreset.NONE

    text = sanitize_persona_text(data.get("persona_text"))
    if preset is not AssistantPersonaPreset.CUSTOM:
        text = ""
    elif len(text) > PERSONA_TEXT_MAX:
        text = text[:PERSONA_TEXT_MAX]

    updated_at: Optional[datetime] = None
    raw_updated = data.get("updated_at")
    if isinstance(raw_updated, str) and raw_updated.strip():
        try:
            updated_at = datetime.fromisoformat(raw_updated.strip())
        except ValueError:
            updated_at = None

    return AssistantStyle(
        tone=tone,
        persona_preset=preset,
        persona_text=text,
        updated_at=updated_at,
    )


def is_blank_style(style: Optional[AssistantStyle]) -> bool:
    """该设置是否等价于「无风格」（提示词零注入）

    Args:
        style: 风格设置

    Returns:
        ``True`` 表示默认语气且无人设内容
    """
    if style is None:
        return True
    if style.tone is not AssistantTone.DEFAULT:
        return False
    if style.persona_preset is AssistantPersonaPreset.NONE:
        return True
    return style.persona_preset is AssistantPersonaPreset.CUSTOM and not style.persona_text
