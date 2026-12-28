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

"""BaseAgent 拆分后的调用链特征测试。

锁定 invoke 主循环、流式/非流式 LLM 调用、工具缓存去重与熔断、
异步挂起终止与最大迭代总结等既有行为。
"""
import json

import pytest

from app.domain.agents.core.agent_base import BaseAgent, _merge_streaming_tool_calls
from app.domain.agents.core.agent_budget_guidance import AgentBudgetGuidanceMixin
from app.domain.agents.core.agent_invoke import AgentInvokeMixin
from app.domain.agents.core.agent_llm import AgentLlmMixin
from app.domain.agents.core.agent_memory_ops import AgentMemoryOpsMixin
from app.domain.agents.core.agent_streaming import AgentStreamingMixin
from app.domain.agents.core.agent_tool import AgentToolMixin
from app.domain.agents.core.agent_tool_messages import AgentToolMessageMixin, _ParsedToolCall
from app.domain.agents.models.tool_result import ToolResult
from app.domain.agents.tools.async_handle import build_suspend_tool_result
from app.domain.app_config.models.app_config import AgentConfig
from app.domain.memory.models.memory import Memory
from app.domain.ports.llm.llm import LLMStreamChunk
from app.domain.sessions.models.event import ErrorEvent, MessageEvent, ToolEvent, ToolEventStatus


class _FakeParser:
    async def invoke(self, text):
        if isinstance(text, str):
            return json.loads(text)
        return text


class _FakeTool:
    def __init__(self, name="echo", handler=None):
        self.name = name
        self.handler = handler
        self.calls = []

    def has_tool(self, tool_name):
        return tool_name == self.name

    def get_tools(self, language=None):
        return [{"type": "function", "function": {"name": self.name, "parameters": {}}}]

    async def invoke(self, tool_name, **arguments):
        self.calls.append((tool_name, arguments))
        if self.handler is not None:
            return await self.handler(tool_name, arguments)
        return ToolResult(success=True, data=f"{tool_name}-ok")


class _FakeLLM:
    supports_images = True

    def __init__(self, invoke_handler=None, stream_handlers=None):
        self.invoke_handler = invoke_handler
        self.stream_handlers = list(stream_handlers or [])
        self.invoke_calls = 0
        self.astream_calls = 0

    async def invoke(self, **kwargs):
        self.invoke_calls += 1
        if self.invoke_handler is not None:
            return await self.invoke_handler(**kwargs)
        return {"role": "assistant", "content": "ok"}

    async def astream(self, **kwargs):
        self.astream_calls += 1
        handler = self.stream_handlers.pop(0) if self.stream_handlers else (
            lambda: [LLMStreamChunk(delta_content="默认回答")]
        )
        for chunk in handler():
            yield chunk


def _make_agent(llm, tools=None, config=None, memory=None):
    memory = memory or Memory(messages=[])
    state = {"saves": 0}

    class _Repo:
        async def get_memory(self, sid, name):
            return memory

        async def save_memory(self, sid, name, mem):
            state["saves"] += 1

    repo = _Repo()

    class _Uow:
        session = repo

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

    agent = BaseAgent(
        uow_factory=lambda: _Uow(),
        session_id="s1",
        agent_config=config or AgentConfig(
            stream_final_answer=False,
            stream_thinking=False,
            session_timeout_seconds=0,
            max_retries=2,
        ),
        llm=llm,
        json_parser=_FakeParser(),
        tools=list(tools or []),
    )
    agent._retry_interval = 0
    return agent, memory, state


class _FakeCache:
    def __init__(self, cached=None):
        self.cached = cached
        self.writes = []

    def is_cacheable(self, tool_name, arguments):
        return True

    async def get(self, sid, tool_name, arguments):
        return self.cached

    async def set(self, sid, tool_name, arguments, result):
        self.writes.append((tool_name, arguments, result))


class _FakeIdempotent:
    def __init__(self, existing=None):
        self.existing = existing
        self.writes = []

    def is_dedupable(self, tool_name, arguments):
        return True

    async def get(self, sid, tool_name, arguments):
        return self.existing

    async def set(self, sid, tool_name, arguments, result):
        self.writes.append((tool_name, arguments, result))


def test_legacy_exports_and_mixins_available():
    """原模块保留符号与类继承链"""
    for mixin in (
        AgentLlmMixin,
        AgentStreamingMixin,
        AgentToolMixin,
        AgentToolMessageMixin,
        AgentInvokeMixin,
        AgentMemoryOpsMixin,
        AgentBudgetGuidanceMixin,
    ):
        assert issubclass(BaseAgent, mixin)
    for attr in (
        "_invoke_llm",
        "_stream_llm_invoke",
        "_invoke_tool",
        "_parse_tool_call",
        "_build_tool_message_content",
        "_split_content_into_chunks",
        "_add_to_memory",
        "compact_memory",
        "_inject_budget_warnings",
        "set_user_utterance",
        "invoke",
    ):
        assert hasattr(BaseAgent, attr)
    assert _ParsedToolCall(tool_call_id="c1", tool=None, function_name="f").error_content is None


def test_merge_streaming_tool_calls_accumulates_fragments():
    """流式工具调用分片按 index 合并参数与元数据"""
    accumulated = []
    _merge_streaming_tool_calls(accumulated, [
        {"index": 0, "id": "call-1", "type": "function", "function": {"name": "echo", "arguments": '{"a":'}},
    ])
    _merge_streaming_tool_calls(accumulated, [
        {"index": 0, "function": {"arguments": "1}"}},
    ])
    assert accumulated == [{
        "id": "call-1",
        "type": "function",
        "function": {"name": "echo", "arguments": '{"a":1}'},
    }]


@pytest.mark.asyncio
async def test_stream_llm_invoke_emits_thinking_then_message():
    """流式调用：思考增量、最终聚合思考与完整 message 依次产出"""
    config = AgentConfig(stream_thinking=True, stream_final_answer=False, session_timeout_seconds=0, max_retries=2)
    llm = _FakeLLM(stream_handlers=[lambda: [
        LLMStreamChunk(delta_reasoning="想一", delta_content="答"),
        LLMStreamChunk(delta_reasoning="想二", delta_content="案"),
    ]])
    agent, memory, _state = _make_agent(llm, config=config)

    events = [event async for event in agent._stream_llm_invoke([{"role": "user", "content": "hi"}])]

    assert isinstance(events[0], MessageEvent) and events[0].is_thinking and events[0].is_streaming
    assert isinstance(events[1], MessageEvent) and events[1].is_thinking and events[1].is_streaming
    assert isinstance(events[2], MessageEvent) and events[2].is_thinking and events[2].is_final
    assert events[2].message == "想一 想二".replace(" ", "")
    final = events[3]
    assert isinstance(final, dict)
    assert final["role"] == "assistant" and final["content"] == "答案"
    assert final["reasoning_content"] == "想一想二"
    assert memory.get_messages()[-1]["content"] == "答案"


@pytest.mark.asyncio
async def test_stream_llm_invoke_falls_back_to_non_streaming_on_error():
    """流式异常：降级非流式补全并推送聚合思考与完整 message"""
    def _raise():
        raise RuntimeError("stream broken")

    config = AgentConfig(stream_thinking=True, stream_final_answer=False, session_timeout_seconds=0, max_retries=2,
                         stream_chunk_delay_ms=0)
    async def _invoke_handler(**kwargs):
        return {"role": "assistant", "content": "降级答案", "reasoning_content": "降级思考"}

    llm = _FakeLLM(invoke_handler=_invoke_handler, stream_handlers=[_raise])
    agent, _memory, _state = _make_agent(llm, config=config)

    events = [event async for event in agent._stream_llm_invoke([{"role": "user", "content": "hi"}])]

    thinking_events = [e for e in events if isinstance(e, MessageEvent)]
    assert thinking_events and thinking_events[-1].is_final is True
    final = events[-1]
    assert isinstance(final, dict) and final["content"] == "降级答案"


@pytest.mark.asyncio
async def test_invoke_llm_retries_empty_response_then_returns_filtered_message():
    """空响应触发重试，成功后保留工具调用 reasoning 占位并持久化"""
    responses = [
        {"role": "assistant", "content": ""},
        {"role": "assistant", "content": "", "tool_calls": [{"id": "c1", "type": "function",
                                                              "function": {"name": "echo", "arguments": "{}"}}]},
    ]

    async def _invoke_handler(**kwargs):
        return responses.pop(0)

    llm = _FakeLLM(invoke_handler=_invoke_handler)
    agent, memory, state = _make_agent(llm)

    result = await agent._invoke_llm([{"role": "user", "content": "hi"}])

    assert llm.invoke_calls == 2
    assert result["tool_calls"][0]["id"] == "c1"
    assert result["reasoning_content"]
    assert memory.get_messages()[-1]["role"] == "assistant"
    assert state["saves"] >= 1


@pytest.mark.asyncio
async def test_invoke_llm_recovers_reasoning_400_and_raises_after_exhausting():
    """400 reasoning 缺失触发记忆修复，重试耗尽后抛出 RuntimeError"""
    async def _invoke_handler(**kwargs):
        raise RuntimeError("400 reasoning_content missing")

    repairs = []

    async def _repair():
        repairs.append(1)

    llm = _FakeLLM(invoke_handler=_invoke_handler)
    agent, _memory, _state = _make_agent(llm)
    agent._repair_missing_reasoning = _repair

    with pytest.raises(RuntimeError, match="已达到最大重试次数"):
        await agent._invoke_llm([{"role": "user", "content": "hi"}])
    assert len(repairs) == 2


@pytest.mark.asyncio
async def test_invoke_tool_cache_hit_and_idempotent_dedup_hit():
    """缓存命中直接返回；幂等去重命中追加提示且不调用工具"""
    tool = _FakeTool()
    agent, _memory, _state = _make_agent(_FakeLLM(), tools=[tool])
    agent._tool_cache = _FakeCache(cached=ToolResult(success=True, data="cached"))
    result = await agent._invoke_tool(tool, "echo", {"q": 1})
    assert result.data == "cached"
    assert tool.calls == []

    agent._tool_cache = None
    agent._idempotent_registry = _FakeIdempotent(
        existing=ToolResult(success=True, message="上次结果")
    )
    result2 = await agent._invoke_tool(tool, "echo", {"q": 1})
    assert "上次结果" in result2.message
    assert "[系统提示]" in result2.message
    assert tool.calls == []


@pytest.mark.asyncio
async def test_invoke_tool_retries_then_succeeds_and_postprocesses():
    """工具首次异常后重试成功：写缓存/去重并记录成功指标"""
    attempts = {"n": 0}

    async def _handler(tool_name, arguments):
        attempts["n"] += 1
        if attempts["n"] == 1:
            raise RuntimeError("transient")
        return ToolResult(success=True, message="ok", data="value")

    tool = _FakeTool(handler=_handler)
    agent, _memory, _state = _make_agent(_FakeLLM(), tools=[tool])
    cache = _FakeCache()
    dedup = _FakeIdempotent()
    agent._tool_cache = cache
    agent._idempotent_registry = dedup

    result = await agent._invoke_tool(tool, "echo", {"q": 1})

    assert result.success is True and result.data == "value"
    assert attempts["n"] == 2
    assert len(cache.writes) == 1
    assert len(dedup.writes) == 1


@pytest.mark.asyncio
async def test_invoke_tool_failure_guards_trip_l1_and_l2():
    """连续相同失败触发 L1 熔断，不同参数持续失败触发 L2 整体熔断"""
    async def _fail(tool_name, arguments):
        return ToolResult(success=False, message="business fail")

    tool = _FakeTool(handler=_fail)
    agent, _memory, _state = _make_agent(_FakeLLM(), tools=[tool])
    agent.name = "react"

    for _ in range(agent._TOOL_FAILURE_STREAK_LIMIT):
        await agent._invoke_tool_with_failure_guard(tool, "echo", {"q": 1})
    blocked = await agent._invoke_tool_with_failure_guard(tool, "echo", {"q": 1})
    assert "相同工具与参数" in blocked.message

    for idx in range(agent._TOOL_LEVEL_FAILURE_STREAK_LIMIT + 1):
        await agent._invoke_tool_with_failure_guard(tool, "echo", {"q": 100 + idx})
    blocked_l2 = await agent._invoke_tool_with_failure_guard(tool, "echo", {"q": 999})
    assert "整体熔断" in blocked_l2.message


@pytest.mark.asyncio
async def test_invoke_tool_guard_checks_approval_gate_first():
    """审批门禁拦截时直接返回拦截结果，不执行工具也不计入失败熔断"""
    tool = _FakeTool()
    agent, _memory, _state = _make_agent(_FakeLLM(), tools=[tool])

    class _Gate:
        async def check_and_audit(self, tool_name, arguments, recent_user_texts=None):
            return False, ToolResult(success=False, message="已拦截")

    agent._tool_approval_gate = _Gate()
    result = await agent._invoke_tool_with_failure_guard(tool, "echo", {"q": 1})
    assert result.message == "已拦截"
    assert tool.calls == []


@pytest.mark.asyncio
async def test_invoke_without_tools_emits_final_answer():
    """无工具调用时直接流式输出最终答案"""
    llm = _FakeLLM(stream_handlers=[lambda: [LLMStreamChunk(delta_content="直接回答")]])
    agent, _memory, _state = _make_agent(llm)

    events = [event async for event in agent.invoke("你好")]

    assert len(events) == 1
    assert isinstance(events[0], MessageEvent)
    assert events[0].is_final is True and events[0].message == "直接回答"


@pytest.mark.asyncio
async def test_invoke_serial_tool_call_then_final_answer():
    """串行工具调用：CALLING→CALLED→最终答案，工具消息回填记忆"""
    tool = _FakeTool(name="echo")
    tool_call_json = json.dumps({"q": "hello"})

    def _first_stream():
        return [LLMStreamChunk(delta_tool_calls=[{
            "index": 0,
            "id": "call-1",
            "type": "function",
            "function": {"name": "echo", "arguments": tool_call_json},
        }])]

    llm = _FakeLLM(stream_handlers=[_first_stream, lambda: [LLMStreamChunk(delta_content="完成")]])
    agent, memory, _state = _make_agent(llm, tools=[tool])

    events = [event async for event in agent.invoke("执行")]

    tool_events = [e for e in events if isinstance(e, ToolEvent)]
    assert [e.status for e in tool_events] == [ToolEventStatus.CALLING, ToolEventStatus.CALLED]
    assert tool.calls == [("echo", {"q": "hello"})]
    final = events[-1]
    assert isinstance(final, MessageEvent) and final.message == "完成"
    tool_messages = [m for m in memory.get_messages() if m.get("role") == "tool"]
    assert tool_messages and tool_messages[-1]["tool_call_id"] == "call-1"
    assert tool_messages[-1]["function_name"] == "echo"


@pytest.mark.asyncio
async def test_invoke_parallel_tool_calls_preserve_order_and_batch_meta():
    """并行路径：CALLING 顺序、CALLED 顺序与 parallel_batch 元数据保持"""
    tool_a = _FakeTool(name="tool_a")
    tool_b = _FakeTool(name="tool_b")
    stream_calls = [
        [
            {"index": 0, "id": "call-a", "type": "function",
             "function": {"name": "tool_a", "arguments": "{}"}},
            {"index": 1, "id": "call-b", "type": "function",
             "function": {"name": "tool_b", "arguments": "{}"}},
        ]
    ]

    def _first_stream():
        return [LLMStreamChunk(delta_tool_calls=stream_calls[0])]

    llm = _FakeLLM(stream_handlers=[_first_stream, lambda: [LLMStreamChunk(delta_content="汇总完成")]])
    agent, _memory, _state = _make_agent(llm, tools=[tool_a, tool_b])
    agent._parallel_enabled = True
    agent._max_concurrency = 2
    from types import SimpleNamespace
    agent._concurrency_classifier = SimpleNamespace(partition=lambda tcs: (tcs, []))

    events = [event async for event in agent.invoke("并行")]

    tool_events = [e for e in events if isinstance(e, ToolEvent)]
    assert [(e.status, e.function_name) for e in tool_events] == [
        (ToolEventStatus.CALLING, "tool_a"),
        (ToolEventStatus.CALLING, "tool_b"),
        (ToolEventStatus.CALLED, "tool_a"),
        (ToolEventStatus.CALLED, "tool_b"),
    ]
    called = [e for e in tool_events if e.status == ToolEventStatus.CALLED]
    assert all(e.parallel_batch == 2 for e in called)
    assert events[-1].message == "汇总完成"


@pytest.mark.asyncio
async def test_invoke_async_suspend_result_terminates_loop_immediately():
    """工具返回挂起标记时立即结束本轮 invoke，不调用后续 LLM"""
    async def _suspend_handler(tool_name, arguments):
        return build_suspend_tool_result("task-9")

    tool = _FakeTool(name="task_wait", handler=_suspend_handler)

    def _first_stream():
        return [LLMStreamChunk(delta_tool_calls=[{
            "index": 0,
            "id": "call-s",
            "type": "function",
            "function": {"name": "task_wait", "arguments": "{}"},
        }])]

    llm = _FakeLLM(stream_handlers=[_first_stream, lambda: [LLMStreamChunk(delta_content="不应出现")]])
    agent, _memory, _state = _make_agent(llm, tools=[tool])

    events = [event async for event in agent.invoke("等待任务")]

    assert tool.calls == [("task_wait", {})]
    assert llm.astream_calls == 1
    assert [e.status for e in events if isinstance(e, ToolEvent)] == [
        ToolEventStatus.CALLING,
        ToolEventStatus.CALLED,
    ]


@pytest.mark.asyncio
async def test_invoke_max_iterations_forces_summary():
    """达到最大迭代次数时执行强制总结并返回最终答案"""
    tool = _FakeTool(name="echo")

    def _always_tool_stream():
        return [LLMStreamChunk(delta_tool_calls=[{
            "index": 0,
            "id": "call-loop",
            "type": "function",
            "function": {"name": "echo", "arguments": "{}"},
        }])]

    async def _invoke_handler(**kwargs):
        return {"role": "assistant", "content": "强制总结内容"}

    llm = _FakeLLM(
        invoke_handler=_invoke_handler,
        stream_handlers=[_always_tool_stream] * 5,
    )
    config = AgentConfig(
        max_iterations=1,
        max_retries=2,
        stream_final_answer=False,
        stream_thinking=False,
        session_timeout_seconds=0,
    )
    agent, _memory, _state = _make_agent(llm, tools=[tool], config=config)

    events = [event async for event in agent.invoke("任务")]

    assert len(tool.calls) == 1
    assert llm.invoke_calls == 1
    assert any(isinstance(e, MessageEvent) and e.message == "强制总结内容" for e in events)
    assert not any(isinstance(e, ErrorEvent) for e in events)


@pytest.mark.asyncio
async def test_invoke_max_iterations_summary_failure_emits_error():
    """强制总结失败时返回迭代超限错误事件"""
    tool = _FakeTool(name="echo")

    def _always_tool_stream():
        return [LLMStreamChunk(delta_tool_calls=[{
            "index": 0,
            "id": "call-loop",
            "type": "function",
            "function": {"name": "echo", "arguments": "{}"},
        }])]

    async def _invoke_handler(**kwargs):
        raise RuntimeError("summary down")

    llm = _FakeLLM(
        invoke_handler=_invoke_handler,
        stream_handlers=[_always_tool_stream] * 5,
    )
    config = AgentConfig(
        max_iterations=1,
        max_retries=2,
        stream_final_answer=False,
        stream_thinking=False,
        session_timeout_seconds=0,
    )
    agent, _memory, _state = _make_agent(llm, tools=[tool], config=config)

    events = [event async for event in agent.invoke("任务")]

    assert any(isinstance(e, ErrorEvent) and "最大迭代次数" in e.error for e in events)


@pytest.mark.asyncio
async def test_stream_llm_invoke_generator_can_be_closed_early():
    """提前关闭流式生成器不抛异常"""
    llm = _FakeLLM(stream_handlers=[lambda: [LLMStreamChunk(delta_content="一段回答")]])
    config = AgentConfig(stream_thinking=True, stream_final_answer=False, session_timeout_seconds=0, max_retries=2)
    agent, _memory, _state = _make_agent(llm, config=config)

    gen = agent._stream_llm_invoke([{"role": "user", "content": "hi"}])
    await gen.__anext__()
    await gen.aclose()
