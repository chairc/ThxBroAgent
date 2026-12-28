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

"""ReActAgent._execute_step_impl 拆分后的步骤执行特征测试。

锁定事件序列（STARTED/进度/COMPLETED/FAILED/ASYNC_WAITING）、无工具重试、
幻觉门禁、错误重试耗尽、反问/简报/登录失效/异步挂起与 execute_step 清理。
"""
import json
from types import SimpleNamespace

import pytest

from app.domain.agents.models.tool_result import ToolResult
from app.domain.agents.orchestration import react_agent_step as step_mod
from app.domain.agents.orchestration.react_agent import ReActAgent
from app.domain.agents.tools.async_handle import build_suspend_tool_result
from app.domain.sessions.models.event import (
    ErrorEvent,
    MessageEvent,
    StepEvent,
    StepEventStatus,
    ToolEvent,
    ToolEventStatus,
    WaitEvent,
)
from app.domain.sessions.models.message import Message
from app.domain.sessions.models.plan import ExecutionStatus, Plan, Step


class _FakeParser:
    async def invoke(self, text):
        return json.loads(text) if isinstance(text, str) else text


def _make_agent(invoke, calls=None):
    agent = object.__new__(ReActAgent)
    agent._agent_config = SimpleNamespace(
        special_capability_keywords=[],
        async_tool_enabled=False,
    )
    agent._promoted_final_answer = None
    agent._json_parser = _FakeParser()
    agent.invoke = invoke

    queries = calls if calls is not None else []

    def _record_build(*args, **kwargs):
        queries.append({"query_args": args, "query_kwargs": kwargs})
        return "retry-query"

    agent._build_initial_step_query = lambda *a, **k: "initial-query"
    agent._build_execution_query = _record_build
    agent._build_no_tool_retry_guidance = lambda *a, **k: "GUIDE"
    agent._build_remote_convergence_guidance = lambda *a, **k: "REMOTE"
    return agent


def _patch_verifiers(monkeypatch, *, pure_summary=False, remote=False, requires_tool=False, batch=(True, "")):
    monkeypatch.setattr(step_mod, "is_pure_summary_step", lambda desc, stype=None: pure_summary)
    monkeypatch.setattr(step_mod, "step_references_remote_tools_only", lambda desc: remote)
    monkeypatch.setattr(step_mod, "step_requires_tool_call", lambda desc, stype=None: requires_tool)
    monkeypatch.setattr(step_mod, "verify_batch_completeness", lambda step, language=None: batch)
    monkeypatch.setattr(step_mod, "build_missing_tool_error", lambda desc, language=None: "缺少工具调用")


def _plan_step(description="执行步骤", step_type="execution"):
    plan = Plan(language="zh", goal="目标", steps=[Step(description=description, step_type=step_type)])
    return plan, plan.steps[0]


@pytest.mark.asyncio
async def test_execute_step_no_tool_retry_then_completes(monkeypatch):
    """首次无工具调用触发引导重试，第二次调用工具后完成并解析结果"""
    _patch_verifiers(monkeypatch)
    invocations = []
    final_payload = json.dumps({"success": True, "result": "完成", "attachments": []})

    async def fake_invoke(query, format=None, tool_choice=None, images=None):
        invocations.append({"query": query, "format": format, "tool_choice": tool_choice})
        if len(invocations) == 1:
            yield MessageEvent(role="assistant", message="未调用工具直接回答")
        else:
            yield ToolEvent(
                tool_call_id="c1", tool_name="echo", function_name="echo",
                function_args={}, status=ToolEventStatus.CALLED,
                function_result=ToolResult(success=True, message="ok"),
            )
            yield MessageEvent(role="assistant", message=final_payload)

    agent = _make_agent(fake_invoke)
    plan, step = _plan_step()

    events = [event async for event in agent._execute_step_impl(plan, step, Message(message="任务"))]

    assert len(invocations) == 2
    assert invocations[1]["tool_choice"] == "required"
    assert invocations[1]["format"] == "text"
    assert invocations[1]["query"] == "retry-queryGUIDE"
    assert step.status == ExecutionStatus.COMPLETED
    assert step.success is True and step.result == "完成"
    step_events = [e for e in events if isinstance(e, StepEvent)]
    assert step_events[0].status == StepEventStatus.STARTED
    assert step_events[-1].status == StepEventStatus.COMPLETED


@pytest.mark.asyncio
async def test_execute_step_hallucinated_completion_rejected(monkeypatch):
    """动作类步骤未调用工具即回答：重试后仍无工具则幻觉门禁拒绝并失败"""
    _patch_verifiers(monkeypatch, requires_tool=True)

    async def fake_invoke(query, format=None, tool_choice=None, images=None):
        yield MessageEvent(role="assistant", message="伪造完成结果")

    agent = _make_agent(fake_invoke)
    plan, step = _plan_step(description="创建文件并写入内容")

    events = [event async for event in agent._execute_step_impl(plan, step, Message(message="任务"))]

    assert step.status == ExecutionStatus.FAILED
    assert step.success is False and step.error == "缺少工具调用"
    assert any(isinstance(e, ErrorEvent) and e.error == "缺少工具调用" for e in events)
    failed_steps = [e for e in events if isinstance(e, StepEvent) and e.status == StepEventStatus.FAILED]
    assert failed_steps and "未调用工具" in failed_steps[-1].message


@pytest.mark.asyncio
async def test_execute_step_error_retries_until_exhausted(monkeypatch):
    """错误事件按重试上限逐次重试，耗尽后输出失败步骤事件与原错误事件"""
    _patch_verifiers(monkeypatch)
    invocations = []
    build_calls = []

    async def fake_invoke(query, format=None, tool_choice=None, images=None):
        invocations.append({"query": query, "format": format, "tool_choice": tool_choice})
        yield ErrorEvent(error="boom")

    agent = _make_agent(fake_invoke, calls=build_calls)
    plan, step = _plan_step()

    events = [event async for event in agent._execute_step_impl(plan, step, Message(message="任务"))]

    assert len(invocations) == 3
    assert step.status == ExecutionStatus.FAILED
    assert step.retry_count == 3
    assert any(isinstance(e, ErrorEvent) and e.error == "boom" for e in events)
    failed_steps = [e for e in events if isinstance(e, StepEvent) and e.status == StepEventStatus.FAILED]
    assert len(failed_steps) == 3
    assert all("steps" in c["query_args"] or len(c["query_args"]) >= 2 for c in build_calls)
    assert any(c["query_kwargs"].get("failure_error") == "boom" for c in build_calls)


@pytest.mark.asyncio
async def test_execute_step_ask_user_followup_inquiry_skips_wait(monkeypatch):
    """跟进询问文本不进入 WAITING，避免会话永久挂起"""
    _patch_verifiers(monkeypatch)
    monkeypatch.setattr(step_mod, "_is_likely_question", lambda text: True)
    monkeypatch.setattr(step_mod, "_is_followup_inquiry", lambda text: True)

    async def fake_invoke(query, format=None, tool_choice=None, images=None):
        yield ToolEvent(
            tool_call_id="c1", tool_name="message", function_name="message_ask_user",
            function_args={"text": "需要我帮您进一步分析吗？"},
            status=ToolEventStatus.CALLED,
            function_result=ToolResult(success=True),
        )

    agent = _make_agent(fake_invoke)
    plan, step = _plan_step(description="向用户确认")

    events = [event async for event in agent._execute_step_impl(plan, step, Message(message="任务"))]

    assert not any(isinstance(e, WaitEvent) for e in events)
    assert step.status == ExecutionStatus.COMPLETED


@pytest.mark.asyncio
async def test_execute_step_notify_bubble_progress_and_tool_passthrough(monkeypatch):
    """message_notify_user 转气泡且不下发工具事件；普通工具产出进度与透传事件"""
    _patch_verifiers(monkeypatch)
    final_payload = json.dumps({"success": True, "result": "完成", "attachments": []})

    async def fake_invoke(query, format=None, tool_choice=None, images=None):
        yield ToolEvent(
            tool_call_id="n1", tool_name="message", function_name="message_notify_user",
            function_args={"text": "进度通知"},
            status=ToolEventStatus.CALLING,
        )
        yield ToolEvent(
            tool_call_id="n1", tool_name="message", function_name="message_notify_user",
            function_args={"text": "进度通知"},
            status=ToolEventStatus.CALLED,
            function_result=ToolResult(success=True),
        )
        yield ToolEvent(
            tool_call_id="c1", tool_name="echo", function_name="echo",
            function_args={}, status=ToolEventStatus.CALLED,
            function_result=ToolResult(success=True),
        )
        yield MessageEvent(role="assistant", message=final_payload)

    agent = _make_agent(fake_invoke)
    plan, step = _plan_step()

    events = [event async for event in agent._execute_step_impl(plan, step, Message(message="任务"))]

    bubbles = [e for e in events if isinstance(e, MessageEvent) and e.message == "进度通知"]
    assert len(bubbles) == 1
    tool_events = [e for e in events if isinstance(e, ToolEvent)]
    assert [e.function_name for e in tool_events] == ["echo"]
    progress_events = [
        e for e in events
        if isinstance(e, StepEvent) and e.status == StepEventStatus.STARTED and e.progress == 25
    ]
    assert len(progress_events) == 1
    assert step.status == ExecutionStatus.COMPLETED


@pytest.mark.asyncio
async def test_execute_step_async_suspend_emits_wait_with_task_id(monkeypatch):
    """task_wait 挂起结果：透传工具事件后产出 ASYNC_WAITING 步骤事件与等待事件"""
    _patch_verifiers(monkeypatch)

    async def fake_invoke(query, format=None, tool_choice=None, images=None):
        yield ToolEvent(
            tool_call_id="c1", tool_name="task_wait", function_name="task_wait",
            function_args={}, status=ToolEventStatus.CALLED,
            function_result=build_suspend_tool_result("task-1"),
        )

    agent = _make_agent(fake_invoke)
    plan, step = _plan_step()

    events = [event async for event in agent._execute_step_impl(plan, step, Message(message="任务"))]

    assert isinstance(events[0], StepEvent) and events[0].status == StepEventStatus.STARTED
    assert isinstance(events[1], ToolEvent)
    assert isinstance(events[2], StepEvent) and events[2].status == StepEventStatus.ASYNC_WAITING
    assert isinstance(events[3], MessageEvent)
    assert isinstance(events[4], WaitEvent)
    assert events[4].async_handles == [{"task_id": "task-1"}]


@pytest.mark.asyncio
async def test_execute_step_auth_expired_emits_wait_with_server_hint(monkeypatch):
    """MCP 登录态失效：透传工具事件后产出重新登录提示与等待事件"""
    _patch_verifiers(monkeypatch)

    async def fake_invoke(query, format=None, tool_choice=None, images=None):
        yield ToolEvent(
            tool_call_id="c1", tool_name="mcp_crm", function_name="mcp_crm_query",
            function_args={}, status=ToolEventStatus.CALLED,
            function_result=ToolResult(
                success=False, message="未登录",
                data={"_auth_expired": True, "_server": "crm"},
            ),
        )

    agent = _make_agent(fake_invoke)
    plan, step = _plan_step()

    events = [event async for event in agent._execute_step_impl(plan, step, Message(message="任务"))]

    assert isinstance(events[0], StepEvent) and events[0].status == StepEventStatus.STARTED
    assert isinstance(events[1], ToolEvent)
    assert isinstance(events[2], MessageEvent) and "crm" in events[2].message and "登录" in events[2].message
    assert isinstance(events[3], WaitEvent) and "登录" in events[3].reason


@pytest.mark.asyncio
async def test_execute_step_wrapper_cleans_context_on_error(monkeypatch):
    """execute_step 在实现抛异常时仍执行 finally 清理步骤上下文与语言态"""
    calls = []
    agent = object.__new__(ReActAgent)
    agent._agent_config = SimpleNamespace(special_capability_keywords=[], async_tool_enabled=False)
    agent._shell_profiler = None
    agent._apply_prompt_pack = lambda language: calls.append(("apply_prompt_pack", language))
    agent.set_step_context = lambda desc, step_id=None: calls.append(("set", desc, step_id))
    agent.reset_step_context = lambda: calls.append(("reset",))
    agent._ensure_research_tool_assembled = lambda desc: calls.append(("research", desc))

    async def _ensure_mcp(desc):
        calls.append(("mcp", desc))

    agent._ensure_pending_mcp_tools = _ensure_mcp

    async def _broken_impl(plan, step, message):
        yield StepEvent(step=step, status=StepEventStatus.STARTED, progress=0)
        raise RuntimeError("boom")

    agent._execute_step_impl = _broken_impl
    plan, step = _plan_step()

    with pytest.raises(RuntimeError, match="boom"):
        async for _ in agent.execute_step(plan, step, Message(message="任务")):
            pass

    assert ("set", step.description, step.id) in calls
    assert calls[-1] == ("reset",)
    assert ("research", step.description) in calls
    assert ("mcp", step.description) in calls


def test_split_module_re_exports_and_query_static_helpers():
    """原模块保留提问辅助再导出，Query Mixin 辅助方法可从类访问"""
    from app.domain.agents.orchestration import react_agent as module
    from app.domain.agents.orchestration.react_agent_query import ReActQueryMixin
    from app.domain.agents.orchestration.react_agent_step import ReActStepMixin

    assert callable(module._build_ask_message)
    assert callable(module._normalize_ask_options)
    assert module._MAX_ASK_OPTIONS > 0
    plan = Plan(language="zh", goal="g", steps=[Step(description="s1", status=ExecutionStatus.COMPLETED, success=True, result="ok")])
    context = ReActQueryMixin._build_prior_steps_context(plan, plan.steps[0])
    assert isinstance(context, str)
    assert ReActStepMixin._estimate_step_progress(0) == 0
    assert ReActStepMixin._make_step_event(plan.steps[0], StepEventStatus.STARTED).step.description == "s1"
