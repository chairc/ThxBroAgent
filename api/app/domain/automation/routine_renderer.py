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

"""Q5例程模板渲染器(纯函数,无IO): {{slot}}占位符填充与未填充槽位附注

渲染语义:
- 内置时间变量: {{date}}/{{time}}/{{weekday}} 每次触发自动注入(定时例程的日期型任务)
- 事件槽位: 调用方传入context(webhook payload顶层键值等)按同名填充;
  槽位定义的default_value在context缺失时兜底
- 未填充槽位: 保留原占位符并在消息尾部附注槽位说明——例程模式允许LLM
  以ask_user向用户补齐(区别于即时任务红线), 也可用合理默认继续
- 未知占位符(无槽位定义无内置变量): 原样保留(LLM自行理解,不误删)
"""
import re
from datetime import datetime
from typing import Dict, List, Tuple

from app.core.features import is_reply_language_enabled
from app.domain.agents.language import pick_localized, resolve_working_language

# 占位符语法: {{name}}(容许内侧空白)
_PLACEHOLDER_PATTERN = re.compile(r"\{\{\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*\}\}")

# 内置时间变量名(触发时刻自动注入, 不可被槽位定义遮蔽)
_BUILTIN_DATE = "date"
_BUILTIN_TIME = "time"
_BUILTIN_WEEKDAY = "weekday"

_WEEKDAY_NAMES_ZH = ("周一", "周二", "周三", "周四", "周五", "周六", "周日")
_WEEKDAY_NAMES_EN = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")

_UNFILLED_NOTE_TEMPLATE_ZH = (
    "\n\n[例程槽位提示] 以下参数本次未提供, 已保留占位符: {items}。"
    "可基于上下文使用合理默认值继续; 仅在确有必要时才向用户询问补齐。"
)

_UNFILLED_NOTE_TEMPLATE_EN = (
    "\n\n[Routine slot hint] These parameters were not provided this time; placeholders kept: {items}. "
    "Continue with reasonable defaults from context; only ask the user when truly necessary."
)


def build_builtin_context(now: datetime, language: str | None = None) -> Dict[str, str]:
    """构建内置时间变量上下文(调用方传入触发时刻)

    Args:
        now: 当前时间
        language: 工作语言(星期名按此渲染;None=中文)
    """
    weekday_names = _WEEKDAY_NAMES_ZH if language in (None, "zh") else _WEEKDAY_NAMES_EN
    return {
        _BUILTIN_DATE: now.strftime("%Y-%m-%d"),
        _BUILTIN_TIME: now.strftime("%H:%M"),
        _BUILTIN_WEEKDAY: weekday_names[now.weekday()],
    }


def render_routine_template(
        template: str,
        slot_defaults: Dict[str, str],
        context: Dict[str, str],
        now: datetime,
) -> Tuple[str, List[str]]:
    """渲染例程模板

    Args:
        template: 含{{slot}}占位符的任务模板
        slot_defaults: 槽位名→默认值(渲染值优先级: context > default_value > 未填充)
        context: 触发上下文(webhook payload键值等; 与内置变量合并, 内置优先)
        now: 触发时刻(内置时间变量)

    Returns:
        (渲染后消息, 未填充槽位名列表)
    """
    # 语言跟随模板文本：开关关闭或中文模板固定中文（星期名与槽位提示）
    language = resolve_working_language(template) if is_reply_language_enabled() else None
    merged = {**(context or {}), **build_builtin_context(now, language)}
    unfilled: List[str] = []

    def _replace(match: "re.Match") -> str:
        name = match.group(1)
        if name in merged and str(merged[name]).strip() != "":
            return str(merged[name])
        default = slot_defaults.get(name, "")
        if str(default).strip() != "":
            return str(default)
        # 槽位类占位符未提供 → 记录未填充(内置变量必有值,不会到这里)
        unfilled.append(name)
        return match.group(0)

    rendered = _PLACEHOLDER_PATTERN.sub(_replace, template)

    # 未填充槽位附注(去重保序,仅对已定义槽位说明——未知占位符交给LLM理解)
    defined_unfilled = [n for n in dict.fromkeys(unfilled) if n in slot_defaults]
    if defined_unfilled:
        items = ", ".join(f"{{{{{n}}}}}" for n in defined_unfilled)
        note_template = pick_localized(
            _UNFILLED_NOTE_TEMPLATE_ZH, _UNFILLED_NOTE_TEMPLATE_EN, language,
        )
        rendered += note_template.format(items=items)

    return rendered, defined_unfilled