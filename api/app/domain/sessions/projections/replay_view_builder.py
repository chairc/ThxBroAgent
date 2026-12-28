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

"""S2 轨迹回放聚合视图构建器(replay_view, 纯函数)

将 append-only 事件流聚合为"轮次→步骤→工具调用"的复盘结构,服务:
- Watchdog 介入决策的事后审计(哪一步跑了多久/调了什么工具/结果如何)
- 失败会话快速定位跑偏步骤(结合 fork 从该点分叉重跑)
- A/B 提示词对比的执行轨迹对照

完整率契约(方案S2验收: 复盘视图事件完整率100%):
每事件恰好计入一个桶(轮次/步骤/工具/摘要字段/聚合计数),构建器返回
total_events 与各桶计数之和恒等——心跳/流式中间帧等噪音以聚合计数
收纳(不逐条展示但不丢失),断言见 unit test。

聚合规则:
- 轮次边界: role=user 的 MessageEvent 开启新轮(分叉/唤醒注入消息同款);
  首轮之前的零散事件(title等)归"会话前置"组
- 步骤组: StepEvent 按 step.id 归组(首个事件建组,后续状态变迁推进
  status/ended_at);工具事件归属最近未完成步骤,无活动步骤归轮次级
- 对话: assistant 最终回复(is_final)/提问(is_ask)为轮次结论;
  思考中间轮/心跳计数收纳
"""
from datetime import datetime
from typing import Dict, List, Optional

from pydantic import BaseModel, Field

from app.domain.sessions.models.event import BaseEvent, MessageEvent, StepEvent, ToolEvent


def _tool_result_success(function_result) -> Optional[bool]:
    """提取工具结果成败标记(兼容ToolResult模型与dict载荷,缺省None)"""
    if function_result is None:
        return None
    if isinstance(function_result, dict):
        value = function_result.get("success")
    else:
        value = getattr(function_result, "success", None)
    return value if isinstance(value, bool) else None


class ReplayToolCall(BaseModel):
    """复盘工具调用条目"""
    tool_name: str
    status: str = ""
    parallel_batch: Optional[int] = None
    success: Optional[bool] = None


class ReplayStepGroup(BaseModel):
    """复盘步骤组(单步骤的状态变迁与其工具调用链)"""
    step_id: str
    description: str = ""
    status: str = ""
    started_at: Optional[datetime] = None
    ended_at: Optional[datetime] = None
    tools: List[ReplayToolCall] = Field(default_factory=list)
    tool_call_count: int = 0


class ReplayRound(BaseModel):
    """复盘轮次(一条用户消息到其最终回复的完整执行段)"""
    round_index: int
    user_message: str = ""
    started_at: Optional[datetime] = None
    ended_at: Optional[datetime] = None
    duration_seconds: float = 0.0
    plan_title: str = ""
    plan_steps_count: int = 0
    steps: List[ReplayStepGroup] = Field(default_factory=list)
    ungrouped_tools: List[ReplayToolCall] = Field(default_factory=list)
    final_reply: str = ""
    ask_message: str = ""
    error_summary: str = ""
    wait_handles: int = 0
    thinking_event_count: int = 0
    heartbeat_event_count: int = 0
    other_event_counts: Dict[str, int] = Field(default_factory=dict)
    event_count: int = 0


class ReplayView(BaseModel):
    """复盘聚合视图(轮次序列+完整率元数据)"""
    total_events: int = 0
    grouped_events: int = 0
    rounds: List[ReplayRound] = Field(default_factory=list)
    preamble_event_count: int = 0


def _make_tool_call(event: ToolEvent) -> ReplayToolCall:
    """构造复盘工具调用条目

    Args:
        event: 工具事件

    Returns:
        复盘工具调用条目
    """
    return ReplayToolCall(
        tool_name=event.function_name or event.tool_name or "",
        status=event.status or "",
        parallel_batch=event.parallel_batch,
        success=_tool_result_success(event.function_result),
    )


def _touch_step_group(
        round_: ReplayRound,
        active_steps: Dict[str, ReplayStepGroup],
        step_id: str,
        description: str = "",
) -> ReplayStepGroup:
    """按 id 取活动步骤组，不存在则新建并挂到当前轮次

    Args:
        round_: 当前轮次
        active_steps: 轮次内活动步骤组索引
        step_id: 步骤 id
        description: 步骤描述

    Returns:
        对应步骤组
    """
    if step_id not in active_steps:
        group = ReplayStepGroup(step_id=step_id, description=description)
        active_steps[step_id] = group
        round_.steps.append(group)
    return active_steps[step_id]


def _find_active_step_group(round_: ReplayRound) -> Optional[ReplayStepGroup]:
    """倒序查找最近一个未结束的步骤组

    Args:
        round_: 当前轮次

    Returns:
        最近的未完成步骤组；没有时返回 None
    """
    for group in reversed(round_.steps):
        if group.ended_at is None:
            return group
    return None


def _record_auxiliary_event(round_: ReplayRound, event: BaseEvent) -> None:
    """归档 plan/wait/error 摘要事件，其余按类型计数

    Args:
        round_: 当前轮次
        event: 非消息、非步骤、非工具事件
    """
    type_name = getattr(event, "type", "") or ""
    if type_name == "plan" and getattr(event, "plan", None) is not None:
        round_.plan_title = (event.plan.title or "")[:100]
        round_.plan_steps_count = len(event.plan.steps or [])
    elif type_name == "wait":
        round_.wait_handles += len(getattr(event, "async_handles", None) or [])
    elif type_name == "error":
        round_.error_summary = (getattr(event, "error", "") or "")[:200]
    else:
        round_.other_event_counts[type_name] = (
            round_.other_event_counts.get(type_name, 0) + 1
        )


def _apply_non_message_event(
        round_: ReplayRound,
        event: BaseEvent,
        active_steps: Dict[str, ReplayStepGroup],
) -> None:
    """把步骤、工具与摘要事件归档到当前轮次

    Args:
        round_: 当前轮次
        event: 非消息事件
        active_steps: 轮次内活动步骤组索引
    """
    if isinstance(event, StepEvent):
        group = _touch_step_group(
            round_, active_steps, event.step.id, event.step.description or "",
        )
        group.status = event.status or group.status
        group.started_at = group.started_at or event.created_at
        if event.status in ("completed", "failed", "async_waiting"):
            group.ended_at = event.created_at
    elif isinstance(event, ToolEvent):
        call = _make_tool_call(event)
        # 归属最近未完成步骤(倒序找无ended_at的组),否则轮次级
        target = _find_active_step_group(round_)
        if target is not None:
            target.tools.append(call)
            target.tool_call_count += 1
        else:
            round_.ungrouped_tools.append(call)
    else:
        _record_auxiliary_event(round_, event)


def _consume_assistant_message(round_: ReplayRound, event: MessageEvent) -> None:
    """归类 assistant 消息：心跳/思考计数或提问/最终回复结论

    Args:
        round_: 当前轮次
        event: assistant 消息事件
    """
    if getattr(event, "is_heartbeat", False):
        round_.heartbeat_event_count += 1
    elif getattr(event, "is_thinking", False) or not getattr(event, "is_final", False):
        round_.thinking_event_count += 1
    elif getattr(event, "is_ask", False):
        round_.ask_message = (event.message or "")[:200]
    else:
        round_.final_reply = (event.message or "")[:200]


def _start_round(rounds: List[ReplayRound], event: MessageEvent) -> ReplayRound:
    """开启新一轮并追加到轮次列表

    Args:
        rounds: 已构建的轮次列表
        event: role=user 的消息事件

    Returns:
        新建的当前轮次
    """
    round_ = ReplayRound(
        round_index=len(rounds) + 1,
        user_message=(event.message or "")[:200],
        started_at=event.created_at,
    )
    round_.event_count += 1
    rounds.append(round_)
    return round_


def _finalize_rounds(rounds: List[ReplayRound], events: List[BaseEvent]) -> None:
    """补齐轮次结束时间并计算耗时

    结束边界取下一轮开始时间，防止跨轮回扫。

    Args:
        rounds: 轮次列表
        events: 原始事件流
    """
    for i, round_ in enumerate(rounds):
        if round_.started_at is None:
            continue
        next_started = rounds[i + 1].started_at if i + 1 < len(rounds) else None
        round_.ended_at = round_.ended_at or _last_event_time(
            events, round_.started_at, next_started,
        )
        if round_.ended_at is not None:
            delta = (round_.ended_at - round_.started_at).total_seconds()
            round_.duration_seconds = max(delta, 0.0)


def build_replay_view(events: List[BaseEvent]) -> ReplayView:
    """构建复盘聚合视图(纯函数)

    Args:
        events: 会话事件流(时间正序)

    Returns:
        ReplayView——grouped_events 与 total_events 恒等(完整率100%)
    """
    view = ReplayView(total_events=len(events))
    rounds: List[ReplayRound] = []
    current: Optional[ReplayRound] = None
    active_steps: Dict[str, ReplayStepGroup] = {}

    for event in events:
        if isinstance(event, MessageEvent):
            if event.role == "user":
                # 新轮开始: 挂起上一轮的活动步骤归属
                active_steps = {}
                current = _start_round(rounds, event)
                continue
            # assistant消息: 心跳/思考计数,最终回复/提问为轮次结论
            current.event_count += 1
            _consume_assistant_message(current, event)
            continue

        if current is None:
            # 首轮前的非消息事件: 会话前置计数(title/初始file等)
            view.preamble_event_count += 1
            continue

        current.event_count += 1
        _apply_non_message_event(current, event, active_steps)

    _finalize_rounds(rounds, events)
    view.rounds = rounds
    view.grouped_events = view.preamble_event_count + sum(r.event_count for r in rounds)
    return view


def _last_event_time(
        events: List[BaseEvent],
        round_started_at: datetime,
        next_round_started_at: Optional[datetime],
) -> Optional[datetime]:
    """取轮次最后一个事件的created_at(倒序回扫,越过后续轮次边界即跳过)"""
    for event in reversed(events):
        if not event.created_at:
            continue
        if next_round_started_at and event.created_at > next_round_started_at:
            continue
        if event.created_at >= round_started_at:
            return event.created_at
    return round_started_at
