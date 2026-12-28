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

"""AgentTaskRunner 生命周期 Mixin 的特征测试。

锁定 invoke usage 作用域/累加器刷盘、_invoke_inner 事件泵与异常收口、
取消/终止异常映射、等待事件提前返回及资源销毁/清理委托行为。
"""
import asyncio
from types import SimpleNamespace

import pytest

from app.domain.agents.runtime import agent_task_runner_lifecycle as lifecycle_mod
from app.domain.agents.runtime.agent_task_runner import AgentTaskRunner
from app.domain.sessions.models.event import ErrorEvent, MessageEvent
from app.domain.sessions.models.session import SessionStatus


class _Input:
    def __init__(self, items):
        self.items = list(items)

    async def is_empty(self):
        return not self.items


class _Task:
    def __init__(self, events):
        self.id = "t1"
        self.input_stream = _Input(events)


class _Session:
    def __init__(self, status=SessionStatus.RUNNING):
        self.status = status


class _Uow:
    def __init__(self, session, updates):
        self.session = _SessionRepo(session, updates)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False


class _SessionRepo:
    def __init__(self, session, updates):
        self._session = session
        self._updates = updates

    async def get_by_id(self, session_id):
        return self._session

    async def update_status(self, session_id, status):
        self._updates.append(status)
        self._session.status = status


class _Lifecycle:
    def __init__(self, calls, fail_flow=False, wait_on_event=False):
        self.calls = calls
        self.fail_flow = fail_flow
        self.wait_on_event = wait_on_event
        self.persisted_events = []

    async def send_startup_heartbeat(self, task):
        self.calls.append("heartbeat")

    def bind_shell_progress_publisher(self, task):
        self.calls.append("bind")

    async def persist_event_side_effects(self, task, event):
        self.persisted_events.append(event)
        self.calls.append(("persist", type(event).__name__))
        return self.wait_on_event

    async def emit_degraded_summary(self, task, error):
        self.calls.append(("degraded", error))

    async def emit_metrics_snapshot(self):
        self.calls.append("metrics_snapshot")

    def extract_memories(self):
        self.calls.append("extract_memories")


class _Bootstrap:
    def __init__(self, calls):
        self.calls = calls

    async def prepare_runtime(self):
        self.calls.append("prepare")

    async def cleanup_tools(self):
        self.calls.append("cleanup_tools")


def _make_runner(calls, *, flow_events=None, flow_error=None, session=None, updates=None, wait_on_event=False):
    runner = object.__new__(AgentTaskRunner)
    session = session or _Session()
    updates = updates if updates is not None else []
    runner._task = None
    runner._shell_console_sent_count = {}
    runner._session_id = "s1"
    runner._user_id = "u1"
    runner._user_message_text = ""
    runner.__dict__["_lifecycle_comp"] = _Lifecycle(calls, wait_on_event=wait_on_event)
    runner.__dict__["_bootstrap_comp"] = _Bootstrap(calls)
    runner._uow_factory = lambda: _Uow(session, updates)
    runner.startup_updates = updates
    runner.startup_session = session
    runner.emitted_events = []
    runner.vision_calls = []

    async def _pop_event(task):
        return task.input_stream.items.pop(0)

    async def _sync_attachments(event):
        calls.append("sync_attachments")

    async def _build_images(event):
        calls.append("build_images")
        return []

    async def _vision_hint(task, event, images):
        runner.vision_calls.append((event, images))

    async def _run_flow(message):
        calls.append(("run_flow", message.message))
        if flow_error is not None:
            raise flow_error
        for event in (flow_events or []):
            yield event

    def _tag_turn_model(event):
        pass

    async def _put_and_add_event(task, event):
        runner.emitted_events.append(event)
        calls.append(("emit", type(event).__name__))

    async def _handle_cancellation(task, exc_info):
        calls.append("cancellation_handler")

    async def _emit_degraded(task, error):
        calls.append(("degraded_summary", error))

    async def _cleanup_tools():
        calls.append("cleanup_tools")

    def _maybe_extract():
        calls.append("extract_memories")

    runner._pop_event = _pop_event
    runner._sync_message_attachments_to_sandbox = _sync_attachments
    runner._build_message_image_parts = _build_images
    runner._maybe_emit_vision_degrade_hint = _vision_hint
    runner._run_flow = _run_flow
    runner._tag_turn_model = _tag_turn_model
    runner._put_and_add_event = _put_and_add_event
    runner._handle_task_cancellation = _handle_cancellation
    runner._emit_degraded_summary = _emit_degraded
    runner._cleanup_tools = _cleanup_tools
    runner._maybe_extract_memories = _maybe_extract
    return runner, session, updates


@pytest.mark.asyncio
async def test_invoke_inner_happy_path_order_and_cleanup():
    """正常路径：心跳/准备→flow事件→落库副作用→COMPLETED→finally 清理"""
    calls = []
    flow_event = MessageEvent(role="assistant", message="answer")
    runner, _session, updates = _make_runner(calls, flow_events=[flow_event])
    task = _Task([MessageEvent(role="user", message="hi")])

    result = await runner._invoke_inner(task)

    assert result is None
    assert calls == [
        "heartbeat",
        "bind",
        "prepare",
        "sync_attachments",
        "build_images",
        ("run_flow", "hi"),
        ("emit", "MessageEvent"),
        ("persist", "MessageEvent"),
        "cleanup_tools",
        "extract_memories",
        "metrics_snapshot",
    ]
    assert updates == [SessionStatus.COMPLETED]
    assert runner._user_message_text == "hi"
    assert runner.emitted_events[0] is flow_event


@pytest.mark.asyncio
async def test_invoke_inner_wait_event_returns_without_completing_status():
    """WaitEvent 副作用返回 True 时终止本轮且不覆盖会话状态，finally 仍清理"""
    calls = []
    flow_event = MessageEvent(role="assistant", message="wait")
    runner, _session, updates = _make_runner(calls, flow_events=[flow_event], wait_on_event=True)
    task = _Task([MessageEvent(role="user", message="hi")])

    result = await runner._invoke_inner(task)

    assert result is None
    assert updates == []
    assert ("persist", "MessageEvent") in calls
    assert calls[-3:] == ["cleanup_tools", "extract_memories", "metrics_snapshot"]


@pytest.mark.asyncio
async def test_invoke_inner_exception_emits_error_and_returns_error_code():
    """普通异常：降级总结 + ErrorEvent + COMPLETED，返回异常类型名"""
    calls = []
    runner, _session, updates = _make_runner(calls, flow_error=RuntimeError("boom"))
    task = _Task([MessageEvent(role="user", message="hi")])

    result = await runner._invoke_inner(task)

    assert result == "RuntimeError"
    assert ("degraded_summary", "boom") in calls
    assert any(isinstance(e, ErrorEvent) and "boom" in e.error for e in runner.emitted_events)
    assert updates == [SessionStatus.COMPLETED]
    assert "cleanup_tools" in calls


@pytest.mark.asyncio
async def test_invoke_inner_cancelled_error_hands_off_handler_and_reraises():
    """取消异常：交由独立处理器处理后重抛 CancelledError，finally 清理仍执行"""
    calls = []
    runner, _session, updates = _make_runner(calls, flow_error=asyncio.CancelledError())
    task = _Task([MessageEvent(role="user", message="hi")])

    with pytest.raises(asyncio.CancelledError):
        await runner._invoke_inner(task)

    assert "cancellation_handler" in calls
    assert updates == []
    assert "cleanup_tools" in calls


@pytest.mark.asyncio
async def test_invoke_inner_base_exception_preserves_waiting_status_and_reraises():
    """BaseException：降级交付与错误事件，WAITING 状态保持不变并重抛"""
    class _Fatal(BaseException):
        pass

    calls = []
    runner, session, updates = _make_runner(
        calls,
        flow_error=_Fatal(),
        session=_Session(SessionStatus.WAITING),
    )
    task = _Task([MessageEvent(role="user", message="hi")])

    with pytest.raises(_Fatal):
        await runner._invoke_inner(task)

    assert ("degraded_summary", "任务被_Fatal中断") in calls
    assert any(isinstance(e, ErrorEvent) and "_Fatal" in e.error for e in runner.emitted_events)
    assert updates == []
    assert session.status == SessionStatus.WAITING
    assert "cleanup_tools" in calls


@pytest.mark.asyncio
async def test_invoke_usage_scope_flushes_accumulators_with_success_and_error(monkeypatch):
    """invoke 包装器：usage 作用域注入额外 sink，成功/失败均刷盘并传递错误码"""
    records = []
    sinks_seen = []

    class _Scope:
        def __init__(self, metrics, extra_sink=None):
            self.extra_sink = extra_sink

        def __enter__(self):
            sinks_seen.append(self.extra_sink)
            if self.extra_sink is not None:
                self.extra_sink("stats-1")
            return self

        def __exit__(self, *args):
            return False

    monkeypatch.setattr(lifecycle_mod, "llm_usage_scope", lambda metrics, extra_sink=None: _Scope(metrics, extra_sink))

    class _Acc:
        def __init__(self, name):
            self.name = name
            self.flush_calls = []

        def record(self, stats):
            records.append((self.name, "record", stats))

        async def flush(self, **kwargs):
            self.flush_calls.append(kwargs)

    bot_budget = SimpleNamespace(record_usage=lambda stats: records.append(("bot", "record", stats)))
    turn_acc = _Acc("turn")
    credit_acc = _Acc("credit")

    runner = object.__new__(AgentTaskRunner)
    runner._metrics = None
    runner._flow = SimpleNamespace(_bot_budget=bot_budget)
    runner._turn_usage_accumulator = turn_acc
    runner._credit_accumulator = credit_acc

    async def _ok_inner(task):
        return None

    runner._invoke_inner = _ok_inner
    await runner.invoke(SimpleNamespace(id="t1"))

    assert records == [
        ("bot", "record", "stats-1"),
        ("turn", "record", "stats-1"),
        ("credit", "record", "stats-1"),
    ]
    assert turn_acc.flush_calls[0]["success"] is True
    assert turn_acc.flush_calls[0]["error_code"] is None
    assert credit_acc.flush_calls[0]["success"] is True

    async def _fail_inner(task):
        raise RuntimeError("x")

    runner._invoke_inner = _fail_inner
    with pytest.raises(RuntimeError):
        await runner.invoke(SimpleNamespace(id="t1"))
    assert turn_acc.flush_calls[1]["success"] is False
    assert turn_acc.flush_calls[1]["error_code"] == "RuntimeError"
    assert credit_acc.flush_calls[1]["success"] is False


@pytest.mark.asyncio
async def test_destroy_and_cleanup_delegate_and_swallow_errors():
    """destroy/cleanup_browser/cancel_background_tasks 委托资源释放并吞掉清理异常"""
    calls = []

    class _Sandbox:
        async def destroy(self):
            calls.append("sandbox_destroy")

    class _Browser:
        async def navigate(self, url):
            calls.append(("navigate", url))
            raise RuntimeError("browser down")

    class _Flow:
        async def cancel_background_tasks(self):
            calls.append("flow_cancel")
            raise RuntimeError("cancel fail")

    runner = object.__new__(AgentTaskRunner)
    runner._session_id = "s1"
    runner._sandbox = _Sandbox()
    runner._browser = _Browser()
    runner._flow = _Flow()

    async def _cancel_bg():
        calls.append("cancel_bg")

    async def _cleanup():
        calls.append("cleanup")

    runner.cancel_background_tasks = _cancel_bg
    runner._cleanup_tools = _cleanup

    await runner.destroy()
    assert calls == ["sandbox_destroy", "cancel_bg", "cleanup"]

    await runner.cleanup_browser()
    assert ("navigate", "about:blank") in calls

    # 子流程异常不抛出
    calls.clear()
    await AgentTaskRunner.cancel_background_tasks(runner)
    assert calls == ["flow_cancel"]
    await runner.on_done(SimpleNamespace(id="t1"))
