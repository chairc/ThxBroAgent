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

"""U5 任务工作笔记（复用 sessions.memories JSONB，不建表）

存储位置：`sessions.memories[agent_name].task_state`（Memory 新增可选字段），
单会话序列化 ≤8192 字节，超出按 next → done → constraints 顺序丢弃并标记
`truncated: true`（与 docs/spec.md U5 一致）。

写入由 planner_react 在阶段切换/压缩前调用；读取由 planner_react 每轮首步
调用并把 goal/next/constraints 注入 Planner 系统提示（≤1200 字）。
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Sequence

logger = logging.getLogger(__name__)

TASK_STATE_MAX_BYTES = 8192
TASK_NOTES_INJECT_MAX_CHARS = 1200
NOTE_MARKER = "[任务工作笔记]"

_MAX_ITEMS = 10
_ITEM_CLIP = 120
_GOAL_CLIP = 300


def _clip(text: Any, limit: int) -> str:
    value = " ".join(str(text or "").split())
    if len(value) <= limit:
        return value
    return value[: max(1, limit - 1)] + "…"


def build_task_state(plan: Any, *, phase: str = "", round_no: int = 0) -> Dict[str, Any]:
    """从当前计划生成任务工作笔记（纯函数，无 IO）

    done/next 用"第N步 描述"表述，constraints 取步骤验收判据（去重）。
    列表各截断到 10 条、单条 120 字；字节上限由 enforce_byte_cap 兜底。

    Args:
        plan: 计划
        phase: 阶段
        round_no: 轮次序号
    """
    steps: Sequence[Any] = getattr(plan, "steps", None) or []
    goal = _clip(getattr(plan, "goal", "") or getattr(plan, "title", ""), _GOAL_CLIP)
    done: List[str] = []
    pending: List[str] = []
    constraints: List[str] = []
    for index, step in enumerate(steps, 1):
        label = _clip(getattr(step, "description", ""), _ITEM_CLIP)
        entry = f"第{index}步 {label}"
        if getattr(step, "done", False):
            done.append(entry)
        else:
            pending.append(entry)
        for criterion in (getattr(step, "acceptance_criteria", None) or []):
            item = _clip(criterion, _ITEM_CLIP)
            if item and item not in constraints:
                constraints.append(item)
    return {
        "goal": goal,
        "done": done[:_MAX_ITEMS],
        "next": pending[:_MAX_ITEMS],
        "constraints": constraints[:_MAX_ITEMS],
        "phase": phase or "",
        "round": int(round_no or 0),
        "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "truncated": False,
    }


def _byte_size(state: Dict[str, Any]) -> int:
    return len(json.dumps(state, ensure_ascii=False).encode("utf-8"))


def enforce_byte_cap(state: Dict[str, Any],
                     max_bytes: int = TASK_STATE_MAX_BYTES) -> Dict[str, Any]:
    """按 next → done → constraints 顺序丢弃，确保序列化 ≤ max_bytes

    Args:
        state: 状态
        max_bytes: 最大字节数
    """
    result = dict(state)
    for key in ("next", "done", "constraints"):
        while _byte_size(result) > max_bytes and result.get(key):
            result[key] = list(result[key])[:-1]
            result["truncated"] = True
    return result


def render_task_notes(state: Dict[str, Any] | None,
                      max_chars: int = TASK_NOTES_INJECT_MAX_CHARS) -> str:
    """把任务笔记渲染成提示片段（无内容时返回空串，调用方零注入）

    Args:
        state: 状态
        max_chars: 最大字符数
    """
    if not state:
        return ""
    lines = [NOTE_MARKER]
    if state.get("goal"):
        lines.append(f"目标: {state['goal']}")
    for key, label in (("done", "已完成"), ("next", "下一步"), ("constraints", "约束条件")):
        items = state.get(key) or []
        if items:
            lines.append(f"{label}: " + "；".join(str(item) for item in items))
    text = "\n".join(lines)
    if len(text) > max_chars:
        text = text[: max(1, max_chars - 1)] + "…"
    return text


def inject_into_text(text: str, state: Dict[str, Any] | None,
                     max_chars: int = TASK_NOTES_INJECT_MAX_CHARS) -> str:
    """在用户消息尾部附加任务笔记（读取路径可见且不改动原消息事件）

    Args:
        text: 文本内容
        state: 状态
        max_chars: 最大字符数
    """
    block = render_task_notes(state, max_chars=max_chars)
    if not block:
        return text
    base = (text or "").rstrip()
    return f"{base}\n\n{block}" if base else block