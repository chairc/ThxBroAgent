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

"""会话内对话历史补种回归测试。

背景: 直答通道(DirectReplyRunner)不写Agent记忆,上一轮简单问答之后紧接的
完整Agent轮次会看到"上下文没有历史对话",从而误用跨会话召回
(生产会话06b3dfd5: 金枪鱼/三文鱼对比后要求出报告,模型却生成了无关车型报告)。
"""
from types import SimpleNamespace

import pytest

from app.domain.agents.orchestration.planner_react_flow import PlannerReActFlow
from app.domain.memory.models.memory import Memory
from app.domain.sessions.models.event import DoneEvent, MessageEvent
from app.domain.sessions.models.message import Message


def _dialog_events() -> list:
    """构造一段含失败重试轮的事件流(当前消息为最后一条)"""
    return [
        MessageEvent(role="user", message="帮我对比一下金枪鱼和三文鱼的营养价值"),
        MessageEvent(
            role="assistant", message="金枪鱼偏瘦高蛋白，三文鱼Omega-3更丰富。",
            is_final=True,
        ),
        DoneEvent(),
        # 上一轮失败/重试: 同一请求未获得助手回复
        MessageEvent(role="user", message="给我做一份对比报告"),
        DoneEvent(),
        MessageEvent(role="user", message="给我做一份对比报告"),
    ]


def _new_flow(agents, uow_factory=None) -> PlannerReActFlow:
    """绕过重型构造函数，仅注入方法所需属性"""
    flow = object.__new__(PlannerReActFlow)
    flow._session_id = "s1"
    flow.planner, flow.react = agents
    if uow_factory is not None:
        flow._uow_factory = uow_factory
    return flow


def _fake_agent(name: str, memory: Memory):
    """最小Agent替身: 只提供补种所需属性"""
    class _FakeAgent:
        def __init__(self) -> None:
            self.name = name
            self._memory = memory
            self._system_prompt = f"system-{name}"

        async def _ensure_memory(self) -> None:
            return None

    return _FakeAgent()


class _FakeSessionRepository:
    """记录save_memory调用的仓储替身"""

    def __init__(self) -> None:
        self.saved: list = []

    async def save_memory(self, session_id: str, agent_name: str, memory: Memory) -> None:
        self.saved.append((session_id, agent_name, list(memory.messages)))


class _FakeUow:
    """最小工作单元替身"""

    def __init__(self, session_repo: _FakeSessionRepository) -> None:
        self.session = session_repo

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args) -> bool:
        return False


def test_recent_dialog_before_message_excludes_current_and_pending() -> None:
    """提取当前消息之前的有效对话: 排除当前指令与尾部未获回复的用户消息"""
    flow = _new_flow((None, None))
    session = SimpleNamespace(events=_dialog_events())

    dialog = flow._recent_dialog_before_message(session, "给我做一份对比报告")

    assert dialog == [
        {"role": "user", "content": "帮我对比一下金枪鱼和三文鱼的营养价值"},
        {"role": "assistant", "content": "金枪鱼偏瘦高蛋白，三文鱼Omega-3更丰富。"},
    ]


@pytest.mark.asyncio
async def test_hydrate_memory_from_session_events_seeds_both_agents() -> None:
    """空记忆补种: 系统提示在首位,对话历史来自当前会话事件,并持久化"""
    session_repo = _FakeSessionRepository()
    planner = _fake_agent("planner", Memory(messages=[]))
    react = _fake_agent("react", Memory(messages=[]))
    flow = _new_flow(
        (planner, react), uow_factory=lambda: _FakeUow(session_repo),
    )
    session = SimpleNamespace(events=_dialog_events())

    await flow._hydrate_memory_from_session_events(
        session, Message(message="给我做一份对比报告"),
    )

    for agent in (planner, react):
        messages = agent._memory.messages
        assert messages[0] == {
            "role": "system", "content": f"system-{agent.name}",
        }
        assert [m["role"] for m in messages[1:]] == ["user", "assistant"]
        assert "金枪鱼" in messages[1]["content"]
    assert [(sid, name) for sid, name, _ in session_repo.saved] == [
        ("s1", "planner"), ("s1", "react"),
    ]


@pytest.mark.asyncio
async def test_hydrate_skips_when_dialog_memory_exists() -> None:
    """已有对话记忆(完整Agent轮次)不重复补种"""
    session_repo = _FakeSessionRepository()
    existing = Memory(messages=[
        {"role": "system", "content": "system-planner"},
        {"role": "user", "content": "已有对话"},
        {"role": "assistant", "content": "已有回复"},
    ])
    planner = _fake_agent("planner", existing)
    react = _fake_agent("react", Memory(messages=[]))
    flow = _new_flow(
        (planner, react), uow_factory=lambda: _FakeUow(session_repo),
    )
    session = SimpleNamespace(events=_dialog_events())

    await flow._hydrate_memory_from_session_events(
        session, Message(message="给我做一份对比报告"),
    )

    assert [m["content"] for m in planner._memory.messages] == [
        "system-planner", "已有对话", "已有回复",
    ]
    # react仍为空记忆,可正常补种
    assert [m["role"] for m in react._memory.messages] == [
        "system", "user", "assistant",
    ]
