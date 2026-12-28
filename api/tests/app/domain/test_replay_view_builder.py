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

"""轨迹回放聚合视图构建器行为特征测试。"""
from datetime import datetime, timedelta

from app.domain.sessions.models.event import (
    ErrorEvent,
    MessageEvent,
    PlanEvent,
    StepEvent,
    StepEventStatus,
    TitleEvent,
    ToolEvent,
    ToolEventStatus,
    WaitEvent,
)
from app.domain.sessions.models.plan import Plan, Step
from app.domain.sessions.projections.replay_view_builder import build_replay_view


def _ts(seconds: int) -> datetime:
    return datetime(2026, 1, 1, 0, 0, 0) + timedelta(seconds=seconds)


def test_build_replay_view_groups_rounds_steps_tools_and_summaries():
    events = [
        TitleEvent(title="pre", created_at=_ts(0)),
        MessageEvent(role="user", message="U" * 250, created_at=_ts(1)),
        PlanEvent(
            plan=Plan(title="T" * 150, steps=[Step(id="s1", description="d")]),
            created_at=_ts(2),
        ),
        StepEvent(
            step=Step(id="s1", description="d"),
            status=StepEventStatus.STARTED,
            created_at=_ts(3),
        ),
        ToolEvent(
            tool_call_id="c1",
            tool_name="fs",
            function_name="read_file",
            function_args={},
            function_result={"success": True},
            parallel_batch=2,
            status=ToolEventStatus.CALLED,
            created_at=_ts(4),
        ),
        StepEvent(
            step=Step(id="s1", description="d"),
            status=StepEventStatus.COMPLETED,
            created_at=_ts(5),
        ),
        ToolEvent(
            tool_call_id="c2",
            tool_name="fs",
            function_name="write_file",
            function_args={},
            function_result={"success": False},
            status=ToolEventStatus.CALLED,
            created_at=_ts(6),
        ),
        WaitEvent(
            async_handles=[{"task_id": "t1", "tool_name": "x"}],
            reason="r",
            created_at=_ts(7),
        ),
        ErrorEvent(error="E" * 250, created_at=_ts(8)),
        MessageEvent(role="user", message="second", created_at=_ts(10)),
        MessageEvent(role="assistant", message="think", is_thinking=True, created_at=_ts(11)),
        MessageEvent(role="assistant", message="hb", is_heartbeat=True, created_at=_ts(12)),
        MessageEvent(role="assistant", message="A" * 250, is_final=True, created_at=_ts(13)),
        MessageEvent(
            role="assistant", message="ask?", is_final=True, is_ask=True, created_at=_ts(14),
        ),
    ]

    view = build_replay_view(events)

    assert view.total_events == len(events)
    assert view.grouped_events == view.total_events
    assert view.preamble_event_count == 1
    assert len(view.rounds) == 2

    first = view.rounds[0]
    assert first.round_index == 1
    assert first.user_message == "U" * 200
    assert first.started_at == _ts(1)
    # _last_event_time 以严格大于跳过后续轮次事件，边界时间与下一轮开始相同的事件仍归上一轮
    assert first.ended_at == _ts(10)
    assert first.duration_seconds == 9.0
    assert first.plan_title == "T" * 100
    assert first.plan_steps_count == 1
    assert first.wait_handles == 1
    assert first.error_summary == "E" * 200
    assert first.event_count == 8
    assert len(first.steps) == 1
    step_group = first.steps[0]
    assert step_group.step_id == "s1"
    assert step_group.description == "d"
    assert step_group.status == StepEventStatus.COMPLETED
    assert step_group.started_at == _ts(3)
    assert step_group.ended_at == _ts(5)
    assert step_group.tool_call_count == 1
    assert step_group.tools[0].tool_name == "read_file"
    assert step_group.tools[0].parallel_batch == 2
    assert step_group.tools[0].success is True
    assert [call.tool_name for call in first.ungrouped_tools] == ["write_file"]
    assert first.ungrouped_tools[0].success is False

    second = view.rounds[1]
    assert second.round_index == 2
    assert second.user_message == "second"
    assert second.started_at == _ts(10)
    assert second.ended_at == _ts(14)
    assert second.duration_seconds == 4.0
    assert second.thinking_event_count == 1
    assert second.heartbeat_event_count == 1
    assert second.final_reply == "A" * 200
    assert second.ask_message == "ask?"
    assert second.event_count == 5


def test_build_replay_view_empty_and_preamble_only():
    empty = build_replay_view([])
    assert empty.total_events == 0
    assert empty.grouped_events == 0
    assert empty.rounds == []
    assert empty.preamble_event_count == 0

    preamble = build_replay_view([TitleEvent(title="pre", created_at=_ts(0))])
    assert preamble.total_events == 1
    assert preamble.grouped_events == 1
    assert preamble.preamble_event_count == 1
    assert preamble.rounds == []


def test_build_replay_view_counts_other_event_types_inside_round():
    events = [
        MessageEvent(role="user", message="u", created_at=_ts(0)),
        TitleEvent(title="t", created_at=_ts(1)),
        TitleEvent(title="t2", created_at=_ts(2)),
    ]

    view = build_replay_view(events)

    assert view.grouped_events == view.total_events == 3
    assert view.rounds[0].other_event_counts == {"title": 2}
    assert view.rounds[0].ended_at == _ts(2)
    assert view.rounds[0].duration_seconds == 2.0
