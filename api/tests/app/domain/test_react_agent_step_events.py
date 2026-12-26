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

"""ReActAgent 步骤执行异步路径行为特征测试。"""
from types import SimpleNamespace

import pytest

from app.domain.agents.orchestration.react_agent import ReActAgent
from app.domain.sessions.models.event import (
    StepEvent,
    StepEventStatus,
    ToolEvent,
    ToolEventStatus,
    WaitEvent,
)
from app.domain.sessions.models.message import Message
from app.domain.sessions.models.plan import ExecutionStatus, Plan, Step


@pytest.mark.asyncio
async def test_execute_step_emits_started_then_wait_on_ask_user():
    agent = object.__new__(ReActAgent)
    agent._agent_config = SimpleNamespace(
        special_capability_keywords=[],
        async_tool_enabled=False,
    )

    async def fake_invoke(query, format=None, tool_choice=None, images=None):
        yield ToolEvent(
            tool_call_id="tc-1",
            tool_name="message",
            function_name="message_ask_user",
            function_args={"text": "请确认是否继续？"},
            status=ToolEventStatus.CALLED,
        )

    agent.invoke = fake_invoke
    plan = Plan(language="zh", goal="确认方案", steps=[Step(description="向用户确认")])
    step = plan.steps[0]

    events = [
        event async for event in agent._execute_step_impl(plan, step, Message(message="继续"))
    ]

    assert [type(event) for event in events] == [StepEvent, WaitEvent]
    assert events[0].status == StepEventStatus.STARTED
    assert events[0].step.status == ExecutionStatus.RUNNING
    assert events[1].reason == "请确认是否继续？"
