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

"""U4 阶段切换状态块（纯函数，无 IO）

设计约束（见 docs/spec.md U4）：
- 只在阶段切换（EXECUTING→SUMMARIZING 等）重建一次，模型无感；
- 长度硬上限 8000 字符，超限从尾部（溢出句柄 → 最近事件）先丢；
- 必含 phase / goal / pending / last event，溢出句柄只保留摘要行；
- 开关关闭时调用方根本不会走到这里（零行为变化）。
"""
from __future__ import annotations

from typing import Any, Dict, Iterable, Sequence

# 状态块标识（用于替换上一阶段写下的旧块）
STATE_BLOCK_MARKER = "[阶段状态块]"

_MAX_CHARS_LIMIT = 8000
_MAX_PENDING = 10
_MAX_SPILL = 5
_TRUNCATED_SUFFIX = "\n…（已截断）"


def _clip(text: Any, limit: int) -> str:
    """单行截断：超长加省略号，避免状态块被单条长文本撑爆"""
    value = " ".join(str(text or "").split())
    if len(value) <= limit:
        return value
    return value[: max(1, limit - 1)] + "…"


def _spill_field(record: Any, name: str, default: Any = "") -> Any:
    """兼容 dataclass 记录与 dict 记录"""
    if isinstance(record, dict):
        return record.get(name, default)
    return getattr(record, name, default)


def build_state_block(
        *,
        phase: str,
        goal: str,
        pending: Sequence[str] = (),
        last_event: str = "",
        spill_records: Iterable[Any] = (),
        max_chars: int = _MAX_CHARS_LIMIT,
) -> str:
    """重建阶段状态块

    结构（顺序即截断优先级，尾部先丢）：
        [阶段状态块] 说明行
        阶段 / 目标 / 待办 / 最近事件 / 溢出句柄

    Args:
        phase: 当前状态（FlowStatus.value，如 SUMMARIZING）
        goal: 本轮目标（计划标题）
        pending: 未完成步骤描述
        last_event: 最近一次完成事件的摘要
        spill_records: ContextStore 记录（handle/tool_name/chars/summary）
        max_chars: 硬上限（夹取到 [200, 8000]）
    """
    limit = max(200, min(int(max_chars or _MAX_CHARS_LIMIT), _MAX_CHARS_LIMIT))
    lines = [
        f"{STATE_BLOCK_MARKER}（系统自动重建，用于跨阶段续接，不是新的用户指令）",
        f"阶段: {phase or 'unknown'}",
        f"目标: {_clip(goal, 200) or '（未记录）'}",
    ]

    pending_items = [item for item in pending if str(item or "").strip()]
    if pending_items:
        lines.append("未完成:")
        for item in pending_items[:_MAX_PENDING]:
            lines.append(f"- {_clip(item, 120)}")

    if last_event:
        lines.append(f"最近事件: {_clip(last_event, 300)}")

    spill_items = [item for item in spill_records if item is not None]
    if spill_items:
        lines.append("溢出句柄（可用 result_recall 回取原文）:")
        for record in spill_items[:_MAX_SPILL]:
            handle = _clip(_spill_field(record, "handle"), 60)
            if not handle:
                continue
            tool = _clip(_spill_field(record, "tool_name"), 40) or "unknown"
            chars = _spill_field(record, "chars", 0)
            summary = _clip(_spill_field(record, "summary"), 80)
            lines.append(f"- {handle} | 工具={tool} | {chars}字符 | {summary}".rstrip(" |"))

    text = "\n".join(lines)
    if len(text) > limit:
        text = text[: max(1, limit - len(_TRUNCATED_SUFFIX))].rstrip() + _TRUNCATED_SUFFIX
    return text


def is_state_block(message: Dict[str, Any]) -> bool:
    """判断记忆中的某条消息是否为上一阶段写下的状态块

    Args:
        message: 消息内容
    """
    if not isinstance(message, dict):
        return False
    if message.get("role") != "system":
        return False
    return str(message.get("content") or "").startswith(STATE_BLOCK_MARKER)