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

"""聊天模型契约与视觉降级提示测试。

验证 SSE 消息新增的模型标识字段（只增不改）、助手消息打标，以及
无视觉模型收到图片时下发 46004 提示且不阻断本轮。
"""
from types import SimpleNamespace

import pytest

from app.domain.agents.runtime.agent_task_runner import AgentTaskRunner
from app.domain.sessions.models.event import MessageEvent
from app.interfaces.schemas.sessions.event import MessageSSEEvent


def _meta(**overrides):
    """构造模型解析结果替身"""
    payload = dict(
        model_id="m1",
        display_name="官方主模型",
        model_name="deepseek-flash",
        supports_vision=False,
        scope=SimpleNamespace(value="official"),
    )
    payload.update(overrides)
    return SimpleNamespace(**payload)


def test_message_sse_event_carries_model_fields():
    event = MessageEvent(
        role="assistant",
        message="你好",
        model_id="m1",
        model_name="官方主模型",
        model_scope="official",
    )

    sse = MessageSSEEvent.from_event(event)
    dumped = sse.model_dump()["data"]

    assert dumped["model_id"] == "m1"
    assert dumped["model_name"] == "官方主模型"
    assert dumped["model_scope"] == "official"


def test_message_sse_event_model_fields_default_none():
    sse = MessageSSEEvent.from_event(MessageEvent(role="assistant", message="hi"))

    assert sse.data.model_id is None
    assert sse.data.model_name is None
    assert sse.data.model_scope is None


def test_message_sse_event_carries_ask_options():
    event = MessageEvent(
        role="assistant",
        message="您希望使用哪种格式？",
        is_ask=True,
        ask_options=["PDF", "Word"],
    )

    sse = MessageSSEEvent.from_event(event)

    assert sse.data.is_ask is True
    assert sse.data.ask_options == ["PDF", "Word"]


def test_message_sse_event_ask_options_default_empty():
    sse = MessageSSEEvent.from_event(MessageEvent(role="assistant", message="hi"))

    assert sse.data.is_ask is False
    assert sse.data.ask_options == []


def test_message_sse_event_carries_heartbeat_flag():
    event = MessageEvent(
        role="assistant",
        message="正在思考，请稍候...",
        is_streaming=True,
        is_heartbeat=True,
    )

    sse = MessageSSEEvent.from_event(event)
    dumped = sse.model_dump()["data"]

    assert dumped["is_heartbeat"] is True


def test_message_sse_event_heartbeat_flag_defaults_false():
    sse = MessageSSEEvent.from_event(MessageEvent(role="assistant", message="hi"))

    assert sse.data.is_heartbeat is False


def test_tag_turn_model_only_touches_assistant_messages():
    runner = AgentTaskRunner.__new__(AgentTaskRunner)
    runner._turn_model_meta = _meta()

    assistant = MessageEvent(role="assistant", message="answer")
    user = MessageEvent(role="user", message="question")
    runner._tag_turn_model(assistant)
    runner._tag_turn_model(user)

    assert assistant.model_id == "m1"
    assert assistant.model_name == "官方主模型"
    assert assistant.model_scope == "official"
    assert user.model_id is None


def test_tag_turn_model_noop_without_selection():
    runner = AgentTaskRunner.__new__(AgentTaskRunner)
    runner._turn_model_meta = None
    event = MessageEvent(role="assistant", message="answer")

    runner._tag_turn_model(event)

    assert event.model_id is None


@pytest.mark.asyncio
async def test_vision_unsupported_emits_46004_hint():
    runner = AgentTaskRunner.__new__(AgentTaskRunner)
    runner._turn_model_meta = _meta(supports_vision=False)
    emitted = []

    async def _capture(task, event):
        emitted.append(event)

    runner._put_and_add_event = _capture
    user_event = SimpleNamespace(attachments=[
        SimpleNamespace(filename="photo.png", mime_type="image/png"),
    ])

    await runner._maybe_emit_vision_degrade_hint(None, user_event, [])

    assert len(emitted) == 1
    assert emitted[0].error_code == "46004"
    assert emitted[0].retryable is False


@pytest.mark.asyncio
async def test_vision_hint_skipped_when_images_delivered():
    runner = AgentTaskRunner.__new__(AgentTaskRunner)
    runner._turn_model_meta = _meta(supports_vision=True)
    emitted = []

    async def _capture(task, event):
        emitted.append(event)

    runner._put_and_add_event = _capture
    user_event = SimpleNamespace(attachments=[
        SimpleNamespace(filename="photo.png", mime_type="image/png"),
    ])

    await runner._maybe_emit_vision_degrade_hint(None, user_event, [object()])

    assert emitted == []


@pytest.mark.asyncio
async def test_vision_hint_skipped_without_images():
    runner = AgentTaskRunner.__new__(AgentTaskRunner)
    runner._turn_model_meta = _meta(supports_vision=False)
    emitted = []

    async def _capture(task, event):
        emitted.append(event)

    runner._put_and_add_event = _capture

    await runner._maybe_emit_vision_degrade_hint(
        None, SimpleNamespace(attachments=[SimpleNamespace(filename="a.txt", mime_type="text/plain")]), [],
    )

    assert emitted == []
