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

"""PlannerReActFlow.invoke 与总结门禁的特征测试。

锁定拆分后的状态机顺序、事件产出、交付门禁重试、看门狗终止、会话恢复顺序与取消清理，
确保职责搬迁未改变既有行为。
"""
from types import SimpleNamespace

import pytest

from app.domain.agents.orchestration import planner_react_flow_phases as phases_mod
from app.domain.agents.orchestration.base_flow import FlowStatus
from app.domain.agents.orchestration.planner_react_flow import PlannerReActFlow
from app.domain.sessions.models.event import (
    DoneEvent,
    ErrorEvent,
    MessageEvent,
    PlanEvent,
    PlanEventStatus,
    SkillEvent,
    TitleEvent,
    ToolEvent,
    ToolEventStatus,
)
from app.domain.sessions.models.plan import ExecutionStatus, Plan, Step
from app.domain.sessions.models.session import SessionStatus


class _FakeSessionRepo:
    """最小会话仓储：返回固定会话并记录状态更新"""

    def __init__(self, session) -> None:
        self.session = session
        self.status_updates: list = []

    async def get_by_id(self, session_id: str):
        return self.session

    async def update_status(self, session_id: str, status) -> None:
        self.status_updates.append((session_id, status))


class _FakeUow:
    def __init__(self, repo: _FakeSessionRepo) -> None:
        self.session = repo

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False


class _FakeSession:
    def __init__(self, status=SessionStatus.PENDING, plan=None) -> None:
        self.status = status
        self.files = []
        self.events = []
        self._plan = plan

    def get_latest_plan(self):
        return self._plan


class _FakeBudgetTracker:
    def __init__(self) -> None:
        self.resets = 0
        self.adjustments: list = []

    def reset(self) -> None:
        self.resets += 1

    def adjust_for_task_type(self, task_type, adjustments=None) -> None:
        self.adjustments.append((task_type, adjustments))


class _FakePlanner:
    def __init__(self, plan: Plan) -> None:
        self.plan = plan
        self.utterances: list = []
        self.calls: list = []

    def set_user_utterance(self, text: str) -> None:
        self.utterances.append(text)

    async def roll_back(self, message) -> None:
        self.calls.append("roll_back")

    async def compact_memory(self) -> None:
        self.calls.append("compact_memory")

    async def create_plan(self, message):
        self.calls.append("create_plan")
        yield PlanEvent(status=PlanEventStatus.CREATED, plan=self.plan)

    async def update_plan(self, plan, step):
        self.calls.append("update_plan")
        yield PlanEvent(status=PlanEventStatus.UPDATED, plan=plan)


class _FakeReact:
    name = "react"

    def __init__(self, plan: Plan) -> None:
        self.plan = plan
        self.utterances: list = []
        self.calls: list = []
        self.step_events: list = []

    def set_user_utterance(self, text: str) -> None:
        self.utterances.append(text)

    async def roll_back(self, message) -> None:
        self.calls.append("roll_back")

    async def compact_memory(self) -> None:
        self.calls.append("compact_memory")

    async def compact_memory_if_needed(self) -> None:
        self.calls.append("compact_memory_if_needed")

    def take_promoted_final_answer(self):
        return None

    async def execute_step(self, plan, step, message):
        self.calls.append(("execute_step", step.id))
        step.status = ExecutionStatus.COMPLETED
        step.success = True
        step.result = f"result-{step.id}"
        for event in self.step_events:
            yield event

    async def summarize(self, known_files=None, progress_notifier=None, language=None):
        self.calls.append(("summarize", tuple(known_files or []), language))
        yield MessageEvent(
            role="assistant",
            message="最终交付",
            is_streaming=False,
            is_final=True,
        )


def _make_flow(monkeypatch, *, task_type: str = "general", step_events: list | None = None):
    """绕过重型构造，组装仅覆盖 invoke 路径的最小流程实例"""
    plan = Plan(
        title="Plan",
        goal="Goal",
        language="zh",
        steps=[Step(id="1", description="步骤一")],
    )
    planner = _FakePlanner(plan)
    react = _FakeReact(plan)
    react.step_events = list(step_events or [])
    session = _FakeSession()
    repo = _FakeSessionRepo(session)
    flow = PlannerReActFlow.__new__(PlannerReActFlow)
    flow._session_id = "s1"
    flow._uow_factory = lambda: _FakeUow(repo)
    flow._budget_tracker = _FakeBudgetTracker()
    flow._experiment_resolver = SimpleNamespace(resolve=lambda sid: ("default", {}))
    flow._planner_llm = None
    flow._fast_llm = None
    flow.planner = planner
    flow.react = react
    flow._watchdog = None
    flow._metrics_collector = None
    flow._bot_budget = None
    flow._task_notes_round = 0
    flow._task_notes_written_phase = ""
    flow._consecutive_skipped_updates = 0
    flow._force_plan_update = False
    flow._current_task_type = task_type
    flow._deliverable_retry_count = 0
    flow._verification_retry_count = 0
    flow._phase_switch_compressed = False
    flow._recent_tool_calls = []
    flow._startup_t0 = None
    flow._startup_plan_logged = False
    flow._working_language = None
    flow.status = FlowStatus.IDLE
    flow.plan = None
    flow._selected_skills = []
    flow._skill_extraction_mode = "off"
    flow._progress_publisher = None
    flow._agent_config = SimpleNamespace(
        delivery_verification_enabled=False,
        delivery_verification_strict_unverifiable=False,
    )
    flow._file_presentation = SimpleNamespace(select_deliverable_files=lambda files: list(files))

    async def _noop_async(*args, **kwargs):
        return None

    async def _empty_events(*args, **kwargs):
        return []

    flow._inject_capability_hints = _noop_async
    flow._inject_task_notes = _noop_async
    flow._inject_memory_snapshot = _noop_async
    flow._inject_skill_index = _noop_async
    flow._inject_selected_skills = _empty_events
    flow._inject_local_env_hint = lambda: None
    flow._mark_round_start = _noop_async
    flow._persist_task_state = _noop_async
    flow._compress_on_phase_switch = _noop_async
    flow._detect_and_inject_attachment_skills = _empty_events
    flow._scan_sandbox_deliverables = _async_value(([], False))

    async def _validate(files):
        return SimpleNamespace(
            total_filtered=0,
            total_declared=len(files),
            total_valid=len(files),
            valid_attachments=list(files),
            log_report=lambda: "",
        )

    flow._validate_deliverables = _validate
    flow._trace_startup = lambda phase: None

    monkeypatch.setattr(phases_mod, "resolve_session_working_language", _async_value(None))
    monkeypatch.setattr(phases_mod, "classify_with_llm", _async_value(task_type))
    monkeypatch.setattr(phases_mod, "should_skip_update_plan", lambda *a, **k: False)
    return flow, planner, react, session, repo


def _async_value(value):
    async def _fn(*args, **kwargs):
        return value

    return _fn


@pytest.mark.asyncio
async def test_invoke_runs_full_state_machine_and_emits_events_in_order(monkeypatch):
    """完整轮次：规划→执行→更新→总结→完成，事件顺序与终态保持"""
    tool_events = [
        ToolEvent(
            status=ToolEventStatus.CALLED,
            tool_call_id="call-1",
            tool_name="write_file",
            function_name="write_file",
            function_args={"path": "a.txt"},
        )
    ]
    flow, planner, react, _session, repo = _make_flow(monkeypatch, step_events=tool_events)

    events = [event async for event in flow.invoke(SimpleNamespace(message="帮我做任务", attachments=[]))]

    types = [type(event).__name__ for event in events]
    assert types == [
        "TitleEvent",
        "MessageEvent",
        "PlanEvent",
        "ToolEvent",
        "PlanEvent",
        "MessageEvent",
        "PlanEvent",
        "DoneEvent",
    ]
    assert isinstance(events[0], TitleEvent) and events[0].title == "Plan"
    assert events[2].status == PlanEventStatus.CREATED
    assert events[4].status == PlanEventStatus.UPDATED
    assert isinstance(events[5], MessageEvent) and events[5].is_final
    assert events[6].status == PlanEventStatus.COMPLETED
    assert isinstance(events[7], DoneEvent)

    assert planner.calls == ["create_plan", "update_plan"]
    assert react.calls == [
        ("execute_step", "1"),
        "compact_memory_if_needed",
        ("summarize", (), "zh"),
    ]
    assert flow.status == FlowStatus.IDLE
    assert flow._recent_tool_calls == [("write_file", "{'path': 'a.txt'}")]
    assert repo.status_updates == [("s1", SessionStatus.RUNNING)]


@pytest.mark.asyncio
async def test_invoke_emits_skill_event_for_selected_skills(monkeypatch):
    """显式选择/附件注入的技能回执产生 SkillEvent 且去重保序"""
    flow, _planner, _react, _session, _repo = _make_flow(monkeypatch)

    async def selected():
        return ["skill-a"]

    async def attachments(message):
        return ["skill-b", "skill-a"]

    flow._inject_selected_skills = selected
    flow._detect_and_inject_attachment_skills = attachments

    events = [event async for event in flow.invoke(SimpleNamespace(message="hi", attachments=[]))]

    skill_events = [event for event in events if isinstance(event, SkillEvent)]
    assert len(skill_events) == 1
    assert skill_events[0].skills == ["skill-a", "skill-b"]


@pytest.mark.asyncio
async def test_executing_phase_watchdog_terminate_marks_pending_and_emits_error():
    """看门狗终止：未完成步骤标记失败、产出 ErrorEvent 并转入 SUMAMRIZING"""
    flow = PlannerReActFlow.__new__(PlannerReActFlow)
    plan = Plan(
        title="t",
        goal="g",
        language="zh",
        steps=[
            Step(id="1", description="done", status=ExecutionStatus.COMPLETED, success=True),
            Step(id="2", description="pending"),
        ],
    )
    flow._session_id = "s1"
    flow.plan = plan
    flow.status = FlowStatus.EXECUTING

    async def _never_called(*args, **kwargs):
        raise AssertionError("终止后不应再执行步骤")

    flow.react = SimpleNamespace(execute_step=_never_called)
    flow._metrics_collector = None
    flow._deliverable_retry_count = 0
    flow._verification_retry_count = 0
    flow._recent_tool_calls = []

    async def assess(**kwargs):
        return SimpleNamespace(reason="stuck")

    flow._watchdog = SimpleNamespace(
        assess=assess,
        decide_action=lambda assessment: "terminate",
        build_user_notice=lambda assessment, language=None: "任务已终止",
    )

    async def _noop(*args, **kwargs):
        return None

    flow._persist_task_state = _noop
    flow._compress_on_phase_switch = _noop

    events = [event async for event in flow._run_executing_phase(plan.steps[1], SimpleNamespace(message="m"))]

    assert len(events) == 1
    assert isinstance(events[0], ErrorEvent)
    assert events[0].error_code == "WATCHDOG_TERMINATED"
    assert plan.steps[1].status == ExecutionStatus.FAILED
    assert flow.status == FlowStatus.SUMMARIZING
    assert flow._deliverable_retry_count == 1


def test_deliverable_gate_retries_once_then_passes():
    """附件门禁：强制交付物任务 0 文件时回退执行并只重试一次"""
    flow = PlannerReActFlow.__new__(PlannerReActFlow)
    flow._session_id = "s1"
    flow.plan = Plan(title="t", goal="g", language="", steps=[])
    flow._current_task_type = "data_analysis"
    flow._deliverable_retry_count = 0
    flow.status = FlowStatus.SUMMARIZING

    events, retry = flow._apply_deliverable_gate([])

    assert retry is True
    assert flow.status == FlowStatus.EXECUTING
    assert flow._deliverable_retry_count == 1
    assert len(flow.plan.steps) == 1
    assert isinstance(events[0], MessageEvent)

    flow.status = FlowStatus.SUMMARIZING
    events2, retry2 = flow._apply_deliverable_gate([])
    assert retry2 is False and events2 == []
    assert flow._deliverable_retry_count == 1


@pytest.mark.asyncio
async def test_verification_gate_retry_and_degraded_delivery():
    """判据核验：未达时先追加修复步骤，超过上限后降级交付并明示未达项"""
    flow = PlannerReActFlow.__new__(PlannerReActFlow)
    flow._session_id = "s1"
    flow.plan = Plan(title="t", goal="g", language="", steps=[])
    flow.status = FlowStatus.SUMMARIZING
    flow._verification_retry_count = 0
    flow._current_task_type = "general"
    flow._agent_config = SimpleNamespace(delivery_verification_enabled=True)
    report = SimpleNamespace(
        blocking_details=lambda strict: ["criteria-a"],
        unverifiable_count=0,
        unverifiable_details=[],
    )

    async def verify(files):
        return report

    flow._verify_plan_criteria = verify

    events, retry, blocking = await flow._apply_verification_gate([])
    assert retry is True
    assert blocking == ["criteria-a"]
    assert flow.status == FlowStatus.EXECUTING
    assert flow._verification_retry_count == 1
    assert len(flow.plan.steps) == 1
    assert isinstance(events[0], MessageEvent) and events[0].message

    flow.status = FlowStatus.SUMMARIZING
    flow._verification_retry_count = 2
    events2, retry2, blocking2 = await flow._apply_verification_gate([])
    assert retry2 is False
    assert blocking2 == ["criteria-a"]
    assert len(flow.plan.steps) == 1
    assert isinstance(events2[0], MessageEvent)


@pytest.mark.asyncio
async def test_prepare_resumed_session_backfills_history_when_no_topic_shift():
    """续接会话：无话题切换时按顺序回滚、压缩、清理图片并补种历史与交付物上下文"""
    calls: list = []
    planner = SimpleNamespace(
        roll_back=_async_recorder(calls, "planner.roll_back"),
        compact_memory=_async_recorder(calls, "planner.compact_memory"),
    )
    react = SimpleNamespace(
        roll_back=_async_recorder(calls, "react.roll_back"),
        compact_memory=_async_recorder(calls, "react.compact_memory"),
    )
    flow = PlannerReActFlow.__new__(PlannerReActFlow)
    flow._session_id = "s1"
    flow.planner = planner
    flow.react = react
    flow._previous_round_finished = lambda session: False
    flow._detect_topic_shift = _async_recorder(calls, "detect_topic_shift")
    flow._reset_agents_task_context = _async_recorder(calls, "reset_agents_task_context")
    flow._strip_historical_images = _async_recorder(calls, "strip_historical_images")
    flow._hydrate_memory_from_session_events = _async_recorder(calls, "hydrate")
    flow._inject_key_facts = _async_recorder(calls, "inject_key_facts")
    flow._inject_deliverables_context = _async_recorder(calls, "inject_deliverables")

    session = _FakeSession(status=SessionStatus.RUNNING)
    await flow._prepare_resumed_session(session, SimpleNamespace(message="继续"))

    assert calls == [
        "planner.roll_back",
        "react.roll_back",
        "planner.compact_memory",
        "react.compact_memory",
        "strip_historical_images",
        "hydrate",
        "inject_key_facts",
        "inject_deliverables",
    ]


@pytest.mark.asyncio
async def test_prepare_resumed_session_resets_context_on_topic_shift():
    """续接会话：话题切换时重置双 Agent 上下文并跳过历史/交付物补种"""
    calls: list = []
    planner = SimpleNamespace(
        roll_back=_async_recorder(calls, "planner.roll_back"),
        compact_memory=_async_recorder(calls, "planner.compact_memory"),
    )
    react = SimpleNamespace(
        roll_back=_async_recorder(calls, "react.roll_back"),
        compact_memory=_async_recorder(calls, "react.compact_memory"),
    )
    flow = PlannerReActFlow.__new__(PlannerReActFlow)
    flow._session_id = "s1"
    flow.planner = planner
    flow.react = react
    flow._previous_round_finished = lambda session: True
    flow._detect_topic_shift = _async_value(True)
    flow._reset_agents_task_context = _async_recorder(calls, "reset_agents_task_context")
    flow._strip_historical_images = _async_recorder(calls, "strip_historical_images")
    flow._hydrate_memory_from_session_events = _async_recorder(calls, "hydrate")
    flow._inject_key_facts = _async_recorder(calls, "inject_key_facts")
    flow._inject_deliverables_context = _async_recorder(calls, "inject_deliverables")

    session = _FakeSession(status=SessionStatus.RUNNING)
    await flow._prepare_resumed_session(session, SimpleNamespace(message="新任务"))

    assert calls == [
        "planner.roll_back",
        "react.roll_back",
        "reset_agents_task_context",
        "planner.compact_memory",
        "react.compact_memory",
        "strip_historical_images",
    ]


@pytest.mark.asyncio
async def test_cancel_background_tasks_swallows_errors():
    """取消后台任务：子工具异常不向外传播，两个工具均被调用"""
    calls: list = []

    def boom():
        calls.append("cancel")
        raise RuntimeError("boom")

    flow = PlannerReActFlow.__new__(PlannerReActFlow)
    flow._session_id = "s1"
    flow._shell_tool = SimpleNamespace(cancel_background_tasks=boom)
    flow._mcp_tool = SimpleNamespace(cancel_background_tasks=lambda: calls.append("mcp_cancel"))

    await flow.cancel_background_tasks()

    assert calls == ["cancel", "mcp_cancel"]


def test_legacy_exports_remain_available():
    """拆分后原模块保留常量再导出与类继承入口"""
    from app.domain.agents.orchestration import planner_react_flow as module

    assert module._ROUND_SCOPE_KEY_PREFIX == "round_scope:"
    assert module._VERIFICATION_RETRY_MAX == 2
    assert hasattr(PlannerReActFlow, "_run_summarizing_phase")
    assert hasattr(PlannerReActFlow, "_prepare_resumed_session")


def _async_recorder(calls: list, name: str):
    async def _recorder(*args, **kwargs):
        calls.append(name)

    return _recorder
