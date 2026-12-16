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

"""Anthropic Messages 适配器单元测试。

覆盖消息/工具转换、非流式响应还原、流式增量、用量上报与
`response_format` 降级（不产生额外请求参数）。
"""
import json
from typing import Any, Dict, List

import httpx
import pytest

from app.domain.app_config.models.app_config import LLMConfig, LLMProvider
from app.domain.ports.llm.usage import LLMUsageStats, llm_usage_scope
from app.infrastructure.external.llm.anthropic import AnthropicLLM


def _config(**overrides: Any) -> LLMConfig:
    """构造 Anthropic 运行时配置"""
    payload = dict(
        provider=LLMProvider.ANTHROPIC,
        base_url="https://api.anthropic.com",
        api_key="sk-ant-test",
        model_name="claude-sonnet-4",
        temperature=0.2,
        max_tokens=1024,
        max_retries=1,
    )
    payload.update(overrides)
    return LLMConfig(**payload)


class _Recorder:
    """记录请求并在结束时返回预设响应"""

    def __init__(self, response: httpx.Response) -> None:
        self.response = response
        self.requests: List[httpx.Request] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.response

    @property
    def payload(self) -> Dict[str, Any]:
        return json.loads(self.requests[-1].content.decode("utf-8"))


class _SequenceRecorder:
    """按顺序返回预设响应，用于验证参数降级后的重发"""

    def __init__(self, responses: List[httpx.Response]) -> None:
        self.responses = responses
        self.requests: List[httpx.Request] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        index = min(len(self.requests) - 1, len(self.responses) - 1)
        return self.responses[index]

    @property
    def payloads(self) -> List[Dict[str, Any]]:
        return [json.loads(request.content.decode("utf-8")) for request in self.requests]


_OPENAI_MESSAGES = [
    {"role": "system", "content": "你是助手"},
    {
        "role": "user",
        "content": [
            {"type": "text", "text": "看图"},
            {"type": "image_url", "image_url": {"url": "data:image/png;base64,aGVsbG8="}},
        ],
    },
    {
        "role": "assistant",
        "content": "",
        "tool_calls": [{
            "id": "call_1",
            "type": "function",
            "function": {"name": "read_file", "arguments": '{"path": "a.txt"}'},
        }],
    },
    {"role": "tool", "tool_call_id": "call_1", "content": "file body"},
]

_TOOLS = [{
    "type": "function",
    "function": {
        "name": "read_file",
        "description": "读取文件",
        "parameters": {"type": "object", "properties": {"path": {"type": "string"}}},
    },
}]


@pytest.mark.asyncio
async def test_invoke_converts_messages_tools_and_reports_usage():
    recorder = _Recorder(httpx.Response(
        200,
        json={
            "content": [
                {"type": "text", "text": "你好"},
                {"type": "tool_use", "id": "toolu_1", "name": "read_file", "input": {"path": "a.txt"}},
            ],
            "usage": {"input_tokens": 10, "output_tokens": 5},
        },
    ))
    llm = AnthropicLLM(_config(), transport=httpx.MockTransport(recorder.handler))
    stats: List[LLMUsageStats] = []

    with llm_usage_scope(None, extra_sink=stats.append):
        message = await llm.invoke(
            _OPENAI_MESSAGES, tools=_TOOLS, response_format={"type": "json_object"},
            tool_choice="required",
        )

    assert str(recorder.requests[0].url) == "https://api.anthropic.com/v1/messages"
    assert recorder.requests[0].headers["x-api-key"] == "sk-ant-test"
    assert recorder.requests[0].headers["anthropic-version"] == "2023-06-01"

    payload = recorder.payload
    assert payload["system"] == "你是助手"
    assert payload["tools"][0]["name"] == "read_file"
    assert payload["tool_choice"] == {"type": "any", "disable_parallel_tool_use": True}
    # response_format 降级：不下发未知字段
    assert "response_format" not in payload

    user_blocks = payload["messages"][0]["content"]
    assert user_blocks[0] == {"type": "text", "text": "看图"}
    assert user_blocks[1]["source"]["type"] == "base64"
    assert user_blocks[1]["source"]["media_type"] == "image/png"
    assistant_blocks = payload["messages"][1]["content"]
    assert assistant_blocks[0]["type"] == "tool_use"
    assert assistant_blocks[0]["input"] == {"path": "a.txt"}
    tool_result = payload["messages"][2]["content"][0]
    assert tool_result["type"] == "tool_result"
    assert tool_result["tool_use_id"] == "call_1"

    assert message["content"] == "你好"
    assert message["tool_calls"][0]["function"]["name"] == "read_file"
    assert json.loads(message["tool_calls"][0]["function"]["arguments"]) == {"path": "a.txt"}

    assert stats[0].prompt_tokens == 10
    assert stats[0].completion_tokens == 5


@pytest.mark.asyncio
async def test_astream_emits_text_tool_deltas_and_usage():
    sse = "".join([
        'data: {"type":"message_start","message":{"usage":{"input_tokens":10,"output_tokens":0}}}\n\n',
        'data: {"type":"content_block_start","index":0,"content_block":{"type":"tool_use","id":"toolu_1","name":"read_file"}}\n\n',
        'data: {"type":"content_block_delta","index":0,"delta":{"type":"input_json_delta","partial_json":"{\\"path\\":"}}\n\n',
        'data: {"type":"content_block_delta","index":0,"delta":{"type":"input_json_delta","partial_json":"\\"a.txt\\"}"}}\n\n',
        'data: {"type":"content_block_delta","index":1,"delta":{"type":"text_delta","text":"完成"}}\n\n',
        'data: {"type":"message_delta","delta":{"stop_reason":"tool_use"},"usage":{"output_tokens":7}}\n\n',
    ])
    recorder = _Recorder(httpx.Response(200, content=sse.encode("utf-8")))
    llm = AnthropicLLM(_config(), transport=httpx.MockTransport(recorder.handler))
    stats: List[LLMUsageStats] = []

    chunks = []
    with llm_usage_scope(None, extra_sink=stats.append):
        async for chunk in llm.astream(_OPENAI_MESSAGES, tools=_TOOLS):
            chunks.append(chunk)

    assert recorder.payload["stream"] is True
    assert "".join(chunk.delta_content for chunk in chunks) == "完成"
    tool_deltas = [
        item for chunk in chunks if chunk.delta_tool_calls for item in chunk.delta_tool_calls
    ]
    assert tool_deltas[0]["function"]["name"] == "read_file"
    assert tool_deltas[1]["function"]["arguments"] == '{"path":'
    assert chunks[-1].finish_reason == "tool_calls"

    assert stats[0].prompt_tokens == 10
    assert stats[0].completion_tokens == 7


@pytest.mark.asyncio
async def test_invoke_merges_consecutive_same_role_and_keeps_tool_results_first():
    recorder = _Recorder(httpx.Response(
        200, json={"content": [{"type": "text", "text": "ok"}], "usage": {}},
    ))
    llm = AnthropicLLM(_config(), transport=httpx.MockTransport(recorder.handler))

    await llm.invoke([
        {"role": "user", "content": "第一段"},
        {"role": "user", "content": "第二段"},
        {"role": "assistant", "content": "答一"},
        {"role": "assistant", "content": "答二"},
        {"role": "tool", "tool_call_id": "call_1", "content": "结果"},
        {"role": "user", "content": "继续"},
    ])

    messages = recorder.payload["messages"]
    assert [message["role"] for message in messages] == ["user", "assistant", "user"]
    assert [block["text"] for block in messages[0]["content"]] == ["第一段", "第二段"]
    assert [block["text"] for block in messages[1]["content"]] == ["答一", "答二"]
    # tool_result 必须位于 user 消息内容开头
    assert messages[2]["content"][0]["type"] == "tool_result"
    assert messages[2]["content"][1] == {"type": "text", "text": "继续"}


@pytest.mark.asyncio
async def test_invoke_injects_thinking_budget_and_forces_temperature():
    recorder = _Recorder(httpx.Response(
        200, json={"content": [{"type": "text", "text": "ok"}], "usage": {}},
    ))
    llm = AnthropicLLM(_config(max_tokens=8192), transport=httpx.MockTransport(recorder.handler))

    await llm.invoke([{"role": "user", "content": "hi"}])

    payload = recorder.payload
    assert payload["thinking"] == {"type": "enabled", "budget_tokens": 7168}
    assert payload["temperature"] == 1


@pytest.mark.asyncio
async def test_invoke_skips_thinking_when_tool_choice_required():
    recorder = _Recorder(httpx.Response(
        200, json={"content": [{"type": "text", "text": "ok"}], "usage": {}},
    ))
    llm = AnthropicLLM(_config(max_tokens=8192), transport=httpx.MockTransport(recorder.handler))

    await llm.invoke([{"role": "user", "content": "hi"}], tools=_TOOLS, tool_choice="required")

    assert "thinking" not in recorder.payload


@pytest.mark.asyncio
async def test_invoke_degrades_thinking_on_400(monkeypatch):
    monkeypatch.setattr(
        "app.infrastructure.external.llm.http_llm_base._select_wait_strategy", lambda _: 0,
    )
    recorder = _SequenceRecorder([
        httpx.Response(400, json={"error": {"message": "thinking.budget_tokens is invalid"}}),
        httpx.Response(200, json={"content": [{"type": "text", "text": "ok"}], "usage": {}}),
    ])
    llm = AnthropicLLM(
        _config(max_tokens=8192, max_retries=2),
        transport=httpx.MockTransport(recorder.handler),
    )

    message = await llm.invoke([{"role": "user", "content": "hi"}])

    assert message["content"] == "ok"
    assert "thinking" in recorder.payloads[0]
    assert "thinking" not in recorder.payloads[1]


@pytest.mark.asyncio
async def test_invoke_degrades_tool_choice_on_400(monkeypatch):
    monkeypatch.setattr(
        "app.infrastructure.external.llm.http_llm_base._select_wait_strategy", lambda _: 0,
    )
    recorder = _SequenceRecorder([
        httpx.Response(400, json={"error": {"message": "tool_choice: unsupported value"}}),
        httpx.Response(200, json={"content": [{"type": "text", "text": "ok"}], "usage": {}}),
    ])
    llm = AnthropicLLM(
        _config(max_tokens=8192, max_retries=2),
        transport=httpx.MockTransport(recorder.handler),
    )

    await llm.invoke([{"role": "user", "content": "hi"}], tools=_TOOLS, tool_choice="required")

    assert recorder.payloads[0]["tool_choice"] == {
        "type": "any", "disable_parallel_tool_use": True,
    }
    assert "tool_choice" not in recorder.payloads[1]


@pytest.mark.asyncio
async def test_invoke_strips_images_when_gateway_rejects_them(monkeypatch):
    monkeypatch.setattr(
        "app.infrastructure.external.llm.http_llm_base._select_wait_strategy", lambda _: 0,
    )
    recorder = _SequenceRecorder([
        httpx.Response(400, json={"error": {"message": "image data is not supported"}}),
        httpx.Response(200, json={"content": [{"type": "text", "text": "ok"}], "usage": {}}),
    ])
    llm = AnthropicLLM(
        _config(max_tokens=8192, max_retries=2),
        transport=httpx.MockTransport(recorder.handler),
    )
    messages = [{
        "role": "user",
        "content": [
            {"type": "text", "text": "看图"},
            {"type": "image_url", "image_url": {"url": "https://example.com/a.png"}},
        ],
    }]

    await llm.invoke(messages)

    blocks = recorder.payloads[1]["messages"][0]["content"]
    assert all(block["type"] != "image" for block in blocks)
    assert any("image removed" in block.get("text", "") for block in blocks)


@pytest.mark.asyncio
async def test_http_error_maps_to_non_retryable():
    recorder = _Recorder(httpx.Response(401, text="invalid api key"))
    llm = AnthropicLLM(_config(), transport=httpx.MockTransport(recorder.handler))

    with pytest.raises(Exception) as exc:
        await llm.invoke([{"role": "user", "content": "hi"}])

    assert "401" in str(exc.value)
