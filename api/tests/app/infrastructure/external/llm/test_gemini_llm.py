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

"""Gemini generateContent 适配器单元测试。

覆盖 contents/functionDeclarations 转换、工具结果名称回填、非流式响应还原、
SSE 流式增量、用量（含缓存命中）与 JSON 输出格式映射。
"""
import json
from typing import Any, Dict, List

import httpx
import pytest

from app.domain.app_config.models.app_config import LLMConfig, LLMProvider
from app.domain.ports.llm.usage import LLMUsageStats, llm_usage_scope
from app.infrastructure.external.llm.gemini import GeminiLLM


def _config(**overrides: Any) -> LLMConfig:
    """构造 Gemini 运行时配置"""
    payload = dict(
        provider=LLMProvider.GEMINI,
        base_url="https://generativelanguage.googleapis.com",
        api_key="gm-test-key",
        model_name="gemini-2.5-pro",
        temperature=0.1,
        max_tokens=512,
        max_retries=1,
    )
    payload.update(overrides)
    return LLMConfig(**payload)


class _Recorder:
    """记录请求并返回预设响应"""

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
    {"role": "user", "content": "读取 a.txt"},
    {
        "role": "assistant",
        "content": "",
        "tool_calls": [{
            "id": "call_1",
            "type": "function",
            "function": {"name": "read_file", "arguments": '{"path": "a.txt"}'},
        }],
    },
    {"role": "tool", "tool_call_id": "call_1", "content": '{"content": "body"}'},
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
async def test_invoke_converts_contents_tools_and_reports_usage():
    recorder = _Recorder(httpx.Response(
        200,
        json={
            "candidates": [{
                "content": {
                    "parts": [
                        {"text": "好的"},
                        {"functionCall": {"name": "read_file", "args": {"path": "a.txt"}}},
                    ],
                },
                "finishReason": "STOP",
            }],
            "usageMetadata": {
                "promptTokenCount": 8,
                "candidatesTokenCount": 4,
                "cachedContentTokenCount": 2,
            },
        },
    ))
    llm = GeminiLLM(_config(), transport=httpx.MockTransport(recorder.handler))
    stats: List[LLMUsageStats] = []

    with llm_usage_scope(None, extra_sink=stats.append):
        message = await llm.invoke(
            _OPENAI_MESSAGES, tools=_TOOLS,
            response_format={"type": "json_object"}, tool_choice="required",
        )

    assert str(recorder.requests[0].url) == (
        "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-pro:generateContent"
    )
    assert recorder.requests[0].headers["x-goog-api-key"] == "gm-test-key"

    payload = recorder.payload
    assert payload["systemInstruction"] == {"parts": [{"text": "你是助手"}]}
    assert payload["generationConfig"]["responseMimeType"] == "application/json"
    assert payload["tools"][0]["functionDeclarations"][0]["name"] == "read_file"
    assert payload["toolConfig"] == {"functionCallingConfig": {"mode": "ANY"}}

    contents = payload["contents"]
    assert contents[0] == {"role": "user", "parts": [{"text": "读取 a.txt"}]}
    assert contents[1]["role"] == "model"
    assert contents[1]["parts"][0]["functionCall"] == {
        "name": "read_file", "args": {"path": "a.txt"},
    }
    # 工具结果名称由历史 assistant tool_calls 回填
    assert contents[2]["parts"][0]["functionResponse"] == {
        "name": "read_file", "response": {"content": "body"},
    }

    assert message["content"] == "好的"
    assert json.loads(message["tool_calls"][0]["function"]["arguments"]) == {"path": "a.txt"}
    assert stats[0].prompt_tokens == 8
    assert stats[0].cached_tokens == 2
    assert stats[0].completion_tokens == 4


@pytest.mark.asyncio
async def test_astream_emits_text_tool_calls_and_usage():
    sse = "".join([
        'data: {"candidates":[{"content":{"parts":[{"text":"你好"}]}}]}\n\n',
        'data: {"candidates":[{"content":{"parts":[{"functionCall":{"name":"read_file","args":{"path":"a.txt"}}}]}}]}\n\n',
        'data: {"candidates":[{"content":{"parts":[{"text":"完成"}]},"finishReason":"STOP"}],'
        '"usageMetadata":{"promptTokenCount":8,"candidatesTokenCount":4}}\n\n',
    ])
    recorder = _Recorder(httpx.Response(200, content=sse.encode("utf-8")))
    llm = GeminiLLM(_config(), transport=httpx.MockTransport(recorder.handler))
    stats: List[LLMUsageStats] = []

    chunks = []
    with llm_usage_scope(None, extra_sink=stats.append):
        async for chunk in llm.astream(_OPENAI_MESSAGES, tools=_TOOLS):
            chunks.append(chunk)

    assert ":streamGenerateContent?alt=sse" in str(recorder.requests[0].url)
    assert "".join(chunk.delta_content for chunk in chunks) == "你好完成"
    tool_deltas = [
        item for chunk in chunks if chunk.delta_tool_calls for item in chunk.delta_tool_calls
    ]
    assert tool_deltas[0]["function"]["name"] == "read_file"
    assert chunks[-1].finish_reason == "stop"
    assert stats[0].prompt_tokens == 8
    assert stats[0].completion_tokens == 4


@pytest.mark.asyncio
async def test_invoke_maps_thought_parts_to_reasoning_content():
    recorder = _Recorder(httpx.Response(
        200,
        json={
            "candidates": [{
                "content": {
                    "parts": [
                        {"text": "先想", "thought": True},
                        {"text": "答案"},
                    ],
                },
                "finishReason": "STOP",
            }],
            "usageMetadata": {"promptTokenCount": 3, "candidatesTokenCount": 2},
        },
    ))
    llm = GeminiLLM(_config(), transport=httpx.MockTransport(recorder.handler))

    message = await llm.invoke([{"role": "user", "content": "hi"}])

    assert message["content"] == "答案"
    assert message["reasoning_content"] == "先想"


@pytest.mark.asyncio
async def test_astream_separates_thought_parts_into_reasoning():
    sse = "".join([
        'data: {"candidates":[{"content":{"parts":[{"text":"思考","thought":true}]}}]}\n\n',
        'data: {"candidates":[{"content":{"parts":[{"text":"回答"}]}}]}\n\n',
        'data: {"candidates":[{"content":{"parts":[]},"finishReason":"STOP"}]}\n\n',
    ])
    recorder = _Recorder(httpx.Response(200, content=sse.encode("utf-8")))
    llm = GeminiLLM(_config(), transport=httpx.MockTransport(recorder.handler))

    chunks = [chunk async for chunk in llm.astream([{"role": "user", "content": "hi"}])]

    assert "".join(chunk.delta_content for chunk in chunks) == "回答"
    assert "".join(chunk.delta_reasoning for chunk in chunks) == "思考"
    assert chunks[-1].finish_reason == "stop"


@pytest.mark.asyncio
async def test_invoke_injects_thinking_config():
    recorder = _Recorder(httpx.Response(
        200,
        json={"candidates": [{"content": {"parts": [{"text": "ok"}]}, "finishReason": "STOP"}]},
    ))
    llm = GeminiLLM(_config(max_tokens=8192), transport=httpx.MockTransport(recorder.handler))

    await llm.invoke([{"role": "user", "content": "hi"}])

    assert recorder.payload["generationConfig"]["thinkingConfig"] == {
        "thinkingBudget": 7168,
        "includeThoughts": True,
    }


@pytest.mark.asyncio
async def test_invoke_degrades_thinking_config_on_400(monkeypatch):
    monkeypatch.setattr(
        "app.infrastructure.external.llm.http_llm_base._select_wait_strategy", lambda _: 0,
    )
    recorder = _SequenceRecorder([
        httpx.Response(400, json={"error": {"message": "ThinkingBudget is not supported"}}),
        httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": "ok"}]}, "finishReason": "STOP"}]},
        ),
    ])
    llm = GeminiLLM(
        _config(max_tokens=8192, max_retries=2),
        transport=httpx.MockTransport(recorder.handler),
    )

    message = await llm.invoke([{"role": "user", "content": "hi"}])

    assert message["content"] == "ok"
    assert "thinkingConfig" in recorder.payloads[0]["generationConfig"]
    assert "thinkingConfig" not in recorder.payloads[1]["generationConfig"]


@pytest.mark.asyncio
async def test_invoke_degrades_tool_config_on_400(monkeypatch):
    monkeypatch.setattr(
        "app.infrastructure.external.llm.http_llm_base._select_wait_strategy", lambda _: 0,
    )
    recorder = _SequenceRecorder([
        httpx.Response(400, json={"error": {"message": "toolConfig is not supported"}}),
        httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": "ok"}]}, "finishReason": "STOP"}]},
        ),
    ])
    llm = GeminiLLM(
        _config(max_tokens=8192, max_retries=2),
        transport=httpx.MockTransport(recorder.handler),
    )

    await llm.invoke([{"role": "user", "content": "hi"}], tools=_TOOLS, tool_choice="required")

    assert recorder.payloads[0]["toolConfig"] == {"functionCallingConfig": {"mode": "ANY"}}
    assert "toolConfig" not in recorder.payloads[1]


@pytest.mark.asyncio
async def test_invoke_strips_images_when_gateway_rejects_them(monkeypatch):
    monkeypatch.setattr(
        "app.infrastructure.external.llm.http_llm_base._select_wait_strategy", lambda _: 0,
    )
    recorder = _SequenceRecorder([
        httpx.Response(400, json={"error": {"message": "images are not supported"}}),
        httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": "ok"}]}, "finishReason": "STOP"}]},
        ),
    ])
    llm = GeminiLLM(
        _config(max_tokens=8192, max_retries=2),
        transport=httpx.MockTransport(recorder.handler),
    )
    messages = [{
        "role": "user",
        "content": [
            {"type": "text", "text": "看图"},
            {"type": "image_url", "image_url": {"url": "data:image/png;base64,aGVsbG8="}},
        ],
    }]

    await llm.invoke(messages)

    parts = recorder.payloads[1]["contents"][0]["parts"]
    assert all("inlineData" not in part and "fileData" not in part for part in parts)
    assert any("image removed" in part.get("text", "") for part in parts)


@pytest.mark.asyncio
async def test_invalid_json_tool_arguments_wrapped_as_raw():
    recorder = _Recorder(httpx.Response(
        200,
        json={"candidates": [{"content": {"parts": []}, "finishReason": "STOP"}]},
    ))
    llm = GeminiLLM(_config(), transport=httpx.MockTransport(recorder.handler))

    await llm.invoke([{
        "role": "assistant",
        "content": "",
        "tool_calls": [{
            "id": "call_1",
            "type": "function",
            "function": {"name": "read_file", "arguments": "not-json"},
        }],
    }], tools=_TOOLS)

    args = recorder.payload["contents"][0]["parts"][0]["functionCall"]["args"]
    assert args == {"raw": "not-json"}
