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

"""U3 完成核对（warn）：汇总"是否还有未完成项"

纪律：
- 只读既有结果做汇总，不重算判据、不改完成度文本启发；
- 只提示不阻断：任务是否完成仍由原逻辑决定；
- 输出为可直接下发前端的轻量结构 {kind, text, jump?}，jump 表示前端可跳到哪个面板。
"""
from typing import Any, Dict, Iterable, List, Sequence

# blocker 类型（前端据此决定是否给"查看"入口与跳转目标）
KIND_STEP = "step"
KIND_CRITERIA = "criteria"
KIND_WAIT = "wait"
KIND_QUESTION = "question"
KIND_APPROVAL = "approval"
KIND_FILE = "file"

# 前端跳转目标
JUMP_PLAN = "plan"
JUMP_FILES = "files"
JUMP_TIMELINE = "timeline"

_MAX_TEXT = 120
_MAX_ITEMS = 8


def _field(obj: Any, name: str, default: Any = None) -> Any:
    """兼容 Step 模型与 dict 的字段读取"""
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _status_text(value: Any) -> str:
    """枚举/字符串状态统一为小写字符串"""
    return str(getattr(value, "value", value) or "").strip().lower()


def _clip(text: str, limit: int = _MAX_TEXT) -> str:
    value = (text or "").strip()
    return f"{value[:limit]}…" if len(value) > limit else value


def _step_blockers(plan_steps: Sequence[Any]) -> List[Dict[str, str]]:
    """未完成/失败的步骤

    精度取舍（基于近 7 天 137 条已完成会话的实测）：
    - failed / skipped 一定报（明确信号）；
    - pending / running 只在非 presentation 步骤上报——presentation 步骤本身就是"最终回答"，
      其状态常来不及回写为 completed，报出来会在"直接回复 OK"这类会话上误报；
    - completed 一律视为已收口（即使 success=False，避免把重试成功的历史步骤翻旧账）。
    """
    blockers: List[Dict[str, str]] = []
    for index, step in enumerate(plan_steps, start=1):
        status = _status_text(_field(step, "status"))
        if status in {"", "completed"}:
            continue
        step_type = _status_text(_field(step, "step_type"))
        if status in {"pending", "running"} and step_type == "presentation":
            continue
        desc = _clip(str(_field(step, "description", "") or ""), 60)
        label = f"步骤 {index}「{desc}」" if desc else f"步骤 {index}"
        if status == "failed":
            text = f"{label}执行失败，结果可能不完整"
        elif status == "skipped":
            text = f"{label}已跳过"
        else:
            text = f"{label}未完成"
        blockers.append({"kind": KIND_STEP, "text": text, "jump": JUMP_PLAN})
    return blockers


def evaluate(
    *,
    plan_steps: Sequence[Any] = (),
    unmet_criteria: Iterable[str] = (),
    wait_handles: Sequence[Any] = (),
    pending_question: str = "",
    pending_approvals: int = 0,
    pending_files: Sequence[str] = (),
) -> List[Dict[str, str]]:
    """汇总未完成项

    Args:
        plan_steps: 计划步骤（Step 模型或 dict，读 status/description）
        unmet_criteria: 交付校验已判定未达的判据描述（原样透传，不重新解析）
        wait_handles: 尚未回收的异步任务句柄
        pending_question: 仍在等待用户回答的问题
        pending_approvals: 待审批操作数
        pending_files: 声明了但未回收/未通过校验的产物路径

    Returns:
        [{kind, text, jump?}]，无未完成项时返回空列表（调用方据此不发事件）
    """
    blockers: List[Dict[str, str]] = []

    for item in unmet_criteria or ():
        text = _clip(str(item or ""))
        if text:
            blockers.append({"kind": KIND_CRITERIA, "text": f"判据未满足：{text}", "jump": JUMP_PLAN})

    handles = list(wait_handles or ())
    if handles:
        names = []
        for handle in handles:
            name = _field(handle, "tool_name") or _field(handle, "task_id") or ""
            if name:
                names.append(str(name))
        suffix = f"：{'、'.join(names[:_MAX_ITEMS])}" if names else ""
        blockers.append({
            "kind": KIND_WAIT,
            "text": f"仍有 {len(handles)} 个后台任务未回收{suffix}",
            "jump": JUMP_TIMELINE,
        })

    question = _clip((pending_question or "").strip(), 80)
    if question:
        blockers.append({
            "kind": KIND_QUESTION,
            "text": f"还有 1 个问题等你回答：{question}",
            "jump": JUMP_TIMELINE,
        })

    if pending_approvals and pending_approvals > 0:
        blockers.append({
            "kind": KIND_APPROVAL,
            "text": f"仍有 {int(pending_approvals)} 个操作待审批",
            "jump": JUMP_TIMELINE,
        })

    files = [str(item) for item in (pending_files or ()) if item]
    if files:
        shown = "、".join(files[:_MAX_ITEMS])
        blockers.append({
            "kind": KIND_FILE,
            "text": f"{len(files)} 个产物未收回：{_clip(shown, 80)}",
            "jump": JUMP_FILES,
        })

    blockers.extend(_step_blockers(plan_steps))
    return blockers
