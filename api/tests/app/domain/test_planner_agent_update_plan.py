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

"""PlannerAgent.update_plan 拆分后的特征测试。

覆盖提示词包与语言、失败步骤恢复指令、解析失败保留原计划、
已完成前缀保留/去重/step_type 继承/ID 收敛、修订说明与全完成延展追加。
"""
import json

import pytest

from app.domain.agents.orchestration import planner_agent as planner_mod
from app.domain.agents.orchestration.planner_agent import PlannerAgent
from app.domain.agents.prompts.registry.packs import get_prompt_pack
from app.domain.sessions.models.event import MessageEvent, PlanEvent, PlanEventStatus
from app.domain.sessions.models.plan import ExecutionStatus, Plan, Step


class _FakeParser:
    def __init__(self, payload=None, error=None):
        self.payload = payload
        self.error = error

    async def invoke(self, text):
        if self.error is not None:
            raise self.error
        return self.payload


def _make_agent(events, payload=None, error=None):
    agent = object.__new__(PlannerAgent)
    agent._json_parser = _FakeParser(payload=payload, error=error)
    agent._prompt_language = "zh"
    agent._system_prompt = ""
    agent._skills_prompt = ""
    agent._planner_llm = None
    agent._fast_llm = None
    agent._FALLBACK_PLAN_TITLE = {"zh": "任务", "en": "Task"}
    agent._FALLBACK_PLAN_TEXT = {"zh": "降级", "en": "fallback"}
    recorded = []

    async def fake_invoke(query, *args, **kwargs):
        recorded.append(query)
        for event in events:
            yield event

    agent.invoke = fake_invoke
    agent.recorded_queries = recorded
    return agent


def _plan_json(steps, message="", language="zh"):
    payload_steps = []
    for step in steps:
        item = {"id": step["id"], "description": step["description"]}
        for key in ("status", "success", "result", "step_type"):
            if step.get(key) is not None:
                item[key] = step[key]
        payload_steps.append(item)
    return json.dumps({
        "title": "Plan",
        "goal": "Goal",
        "language": language,
        "message": message,
        "steps": payload_steps,
    })


@pytest.mark.asyncio
async def test_update_plan_preserves_completed_prefix_and_merges_new_steps():
    """已完成前缀保留，未完成步骤替换为 LLM 更新结果并产出 UPDATED 事件"""
    plan = Plan(
        title="P", goal="G", language="zh",
        steps=[
            Step(id="s1", description="done", status=ExecutionStatus.COMPLETED, success=True),
            Step(id="s2", description="old pending", step_type="data_analysis"),
        ],
    )
    payload = json.loads(_plan_json([
        {"id": "s2", "description": "new pending"},
        {"id": "s3", "description": "brand new"},
    ], message="调整步骤"))
    events = [MessageEvent(message=_plan_json([
        {"id": "s2", "description": "new pending"},
        {"id": "s3", "description": "brand new"},
    ], message="调整步骤"))]
    agent = _make_agent(events, payload=payload)

    result = [e async for e in agent.update_plan(plan, plan.steps[0])]

    assert [s.id for s in plan.steps] == ["s1", "s2", "s3"]
    assert plan.steps[0].status == ExecutionStatus.COMPLETED
    assert plan.steps[1].description == "new pending"
    assert plan.steps[2].description == "brand new"
    assert any(isinstance(e, PlanEvent) and e.status == PlanEventStatus.UPDATED for e in result)
    revision = [e for e in result if isinstance(e, MessageEvent) and not getattr(e, "is_thinking", False)]
    assert any(e.message == "调整步骤" for e in revision)


@pytest.mark.asyncio
async def test_update_plan_parse_failure_keeps_original_plan_and_passthrough_thinking():
    """JSON 解析失败保留原计划并产出 UPDATED；thinking 事件原样透传"""
    plan = Plan(title="P", goal="G", language="zh", steps=[Step(id="s1", description="a")])
    agent = _make_agent([
        MessageEvent(message="思考中", is_thinking=True, is_streaming=True),
        MessageEvent(message="not-json"),
    ], error=ValueError("bad json"))

    result = [e async for e in agent.update_plan(plan, plan.steps[0])]

    assert len(plan.steps) == 1 and plan.steps[0].description == "a"
    assert any(isinstance(e, MessageEvent) and e.is_thinking for e in result)
    assert any(isinstance(e, PlanEvent) and e.status == PlanEventStatus.UPDATED for e in result)


@pytest.mark.asyncio
async def test_update_plan_failed_step_injects_recovery_directive_and_language(monkeypatch):
    """FAILED 步骤 query 追加恢复指令；开启语言时回填计划语言"""
    monkeypatch.setattr(planner_mod, "is_reply_language_enabled", lambda: True)
    plan = Plan(title="P", goal="G", language="en", steps=[
        Step(id="s1", description="run", status=ExecutionStatus.FAILED, error="boom"),
    ])
    payload = json.loads(_plan_json([
        {"id": "s2", "description": "retry run"},
    ], language="zh"))
    agent = _make_agent([MessageEvent(message="{}")], payload=payload)

    result = [e async for e in agent.update_plan(plan, plan.steps[0])]

    query = agent.recorded_queries[0]
    assert agent._build_recovery_directive(plan.steps[0]) in query
    assert plan.steps[-1].description == "retry run"
    assert plan.language == "en"
    assert any(isinstance(e, PlanEvent) for e in result)


@pytest.mark.asyncio
async def test_update_plan_inherits_step_type_and_deduplicates_and_collapses_ids():
    """新步骤继承原 step_type、剔除已完成重复步骤、同 id 保留最后出现者"""
    plan = Plan(title="P", goal="G", language="zh", steps=[
        Step(id="s1", description="完成数据清洗", status=ExecutionStatus.COMPLETED, success=True),
        Step(id="s2", description="分析", step_type="data_analysis"),
    ])
    payload = json.loads(_plan_json([
        {"id": "dup", "description": "完成数据清洗"},
        {"id": "s2", "description": "分析新版"},
        {"id": "s2", "description": "分析最终版", "step_type": "data_analysis"},
    ]))
    agent = _make_agent([MessageEvent(message="{}")], payload=payload)

    [e async for e in agent.update_plan(plan, plan.steps[0])]

    descriptions = [s.description for s in plan.steps]
    assert "完成数据清洗" in descriptions  # 仅保留已完成前缀中的原步骤
    assert descriptions.count("完成数据清洗") == 1
    assert descriptions[-1] == "分析最终版"
    assert [s.id for s in plan.steps].count("s2") == 1
    assert plan.steps[-1].step_type == "data_analysis"


@pytest.mark.asyncio
async def test_update_plan_no_revision_message_when_steps_unchanged():
    """步骤未变化时不输出修订说明，仅产出 UPDATED 计划事件"""
    plan = Plan(title="P", goal="G", language="zh", steps=[
        Step(id="s1", description="分析", step_type="data_analysis"),
    ])
    payload = json.loads(_plan_json([
        {"id": "s1", "description": "分析", "step_type": "data_analysis"},
    ]))
    agent = _make_agent([MessageEvent(message="{}")], payload=payload)

    result = [e async for e in agent.update_plan(plan, plan.steps[0])]

    non_plan = [e for e in result if isinstance(e, MessageEvent) and not getattr(e, "is_thinking", False)]
    assert non_plan == []
    assert any(isinstance(e, PlanEvent) and e.status == PlanEventStatus.UPDATED for e in result)


@pytest.mark.asyncio
async def test_update_plan_extends_plan_when_all_steps_completed():
    """全步骤完成时，LLM 返回的未完成新步骤追加为任务延展并提示修订说明"""
    plan = Plan(title="P", goal="G", language="zh", steps=[
        Step(id="s1", description="done", status=ExecutionStatus.COMPLETED, success=True),
    ])
    payload = json.loads(_plan_json([
        {"id": "s1", "description": "done", "status": "completed", "success": True},
        {"id": "s2", "description": "后续扩展"},
    ], message="继续扩展"))
    agent = _make_agent([MessageEvent(message="{}")], payload=payload)

    result = [e async for e in agent.update_plan(plan, plan.steps[0])]

    assert [s.id for s in plan.steps] == ["s1", "s2"]
    messages = [e for e in result if isinstance(e, MessageEvent) and not getattr(e, "is_thinking", False)]
    assert [e.message for e in messages] == ["继续扩展"]
    assert any(isinstance(e, PlanEvent) and e.status == PlanEventStatus.UPDATED for e in result)


def test_prompt_pack_available_for_language_switch():
    """提示词包按语言可选，用于 update_plan 的语言切换"""
    assert get_prompt_pack("zh").update_plan
    assert get_prompt_pack("en").update_plan
