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

"""OpenAI 兼容适配器流式路径行为特征测试。

覆盖正文/思考/tool_calls 分片与 usage 上报、`response_format` 保留策略、
网关拒绝 `stream_options` 的降级重发与限流异常映射。
"""
from types import SimpleNamespace
from typing import Any, Dict, List

import httpx
import pytest
from openai import APIStatusError, RateLimitError

from app.domain.app_config.models.app_config import LLMConfig, LLMProvider
from app.domain.ports.llm.usage import LLMUsageStats, llm_usage_scope
from app.infrastructure.external.llm.exceptions import NonRetryableLLMError, RetryableLLMError
from app.infrastructure.external.llm.openai import OpenAILLM


def _config(**overrides: Any) -> LLMConfig:
    """构造 OpenAI 兼容运行时配置"""
    payload = dict(
        provider=LLMProvider.OPENAI,
        base_url="https://api.example.com/v1",
        api_key="sk-test",
        model_name="deepseek-v4",
        temperature=0.2,
        max_tokens=128,
        max_retries=1,
    )
    payload.update(overrides)
    return LLMConfig(**payload)


def _chunk(
        *,
        content: str = None,
        reasoning: str = None,
        tool_calls: List[Dict[str, Any]] = None,
        finish_reason: str = None,
        usage: Any = None,
        choices: bool = True,
):
    """构造兼容 OpenAI SDK 的流式 chunk 对象"""
    if not choices:
        return SimpleNamespace(usage=usage, choices=[])
    delta_fields: Dict[str, Any] = {}
    if content is not None:
        delta_fields["content"] = content
    if reasoning is not None:
        delta_fields["reasoning_content"] = reasoning
    if tool_calls is not None:
        delta_fields["tool_calls"] = tool_calls
    choice = SimpleNamespace(delta=SimpleNamespace(**delta_fields), finish_reason=finish_reason)
    return SimpleNamespace(usage=usage, choices=[choice])


class _FakeStream:
    """可异步迭代的假流式响应"""

    def __init__(self, chunks: List[Any]) -> None:
        self._chunks = chunks

    async def __aiter__(self):
        for chunk in self._chunks:
            yield chunk


class _FakeCompletions:
    """记录请求并返回预设响应（或抛出预设异常）"""

    def __init__(self, responses: List[Any]) -> None:
        self.responses = responses
        self.calls: List[Dict[str, Any]] = []

    async def create(self, **kwargs: Any):
        self.calls.append(kwargs)
        response = self.responses.pop(0)
        if isinstance(response, BaseException):
            raise response
        return response


async def _make_llm(completions: _FakeCompletions, **overrides: Any) -> OpenAILLM:
    """构造适配器并替换底层 SDK 客户端"""
    llm = OpenAILLM(_config(**overrides))
    await llm._client.close()
    llm._client = SimpleNamespace(chat=SimpleNamespace(completions=completions))
    return llm


def _status_error(status_code: int, message: str) -> APIStatusError:
    """构造带状态码的 OpenAI SDK 错误"""
    request = httpx.Request("POST", "https://api.example.com/v1/chat/completions")
    return APIStatusError(
        message,
        response=httpx.Response(status_code, request=request),
        body=None,
    )


def _chat_response(content: str) -> Any:
    """构造兼容 OpenAI SDK 的非流式响应对象"""
    message = SimpleNamespace(model_dump=lambda: {"role": "assistant", "content": content})
    return SimpleNamespace(
        choices=[SimpleNamespace(message=message)],
        usage=None,
        model_dump=lambda: {"choices": [{"message": message.model_dump()}]},
    )


@pytest.mark.asyncio
async def test_astream_emits_content_reasoning_tool_deltas_and_usage():
    usage = SimpleNamespace(
        prompt_tokens=10,
        completion_tokens=7,
        prompt_tokens_details=SimpleNamespace(cached_tokens=3),
    )
    stream = _FakeStream([
        _chunk(reasoning="思考"),
        _chunk(content="你好"),
        _chunk(
            tool_calls=[{
                "index": 0,
                "id": "call_1",
                "function": {"name": "read_file", "arguments": "{}"},
            }],
            finish_reason="tool_calls",
        ),
        _chunk(usage=usage, choices=False),
    ])
    completions = _FakeCompletions([stream])
    llm = await _make_llm(completions)
    stats: List[LLMUsageStats] = []
    chunks = []

    with llm_usage_scope(None, extra_sink=stats.append):
        async for chunk in llm.astream(
                [{"role": "user", "content": "hi"}],
                response_format={"type": "json_object"},
        ):
            chunks.append(chunk)

    request = completions.calls[0]
    assert request["stream"] is True
    assert request["stream_options"] == {"include_usage": True}
    # 默认移除 response_format，避免纯文本输出出现 JSON 片段
    assert "response_format" not in request
    assert "".join(chunk.delta_content for chunk in chunks) == "你好"
    assert "".join(chunk.delta_reasoning for chunk in chunks) == "思考"
    tool_deltas = [
        item for chunk in chunks if chunk.delta_tool_calls for item in chunk.delta_tool_calls
    ]
    assert tool_deltas[0]["function"]["name"] == "read_file"
    assert chunks[-1].finish_reason == "tool_calls"
    assert stats[0].prompt_tokens == 10
    assert stats[0].cached_tokens == 3
    assert stats[0].completion_tokens == 7
    assert stats[0].ttft_seconds is not None


@pytest.mark.asyncio
async def test_astream_keeps_response_format_when_requested():
    completions = _FakeCompletions([_FakeStream([_chunk(content="ok")])])
    llm = await _make_llm(completions)

    chunks = [
        chunk async for chunk in llm.astream(
            [{"role": "user", "content": "hi"}],
            response_format={"type": "json_object"},
            keep_response_format=True,
        )
    ]

    assert completions.calls[0]["response_format"] == {"type": "json_object"}
    assert "".join(chunk.delta_content for chunk in chunks) == "ok"


@pytest.mark.asyncio
async def test_astream_retries_without_stream_options_on_400():
    completions = _FakeCompletions([
        _status_error(400, "stream_options unsupported"),
        _FakeStream([_chunk(content="ok")]),
    ])
    llm = await _make_llm(completions)

    chunks = [chunk async for chunk in llm.astream([{"role": "user", "content": "hi"}])]

    assert len(completions.calls) == 2
    assert "stream_options" in completions.calls[0]
    assert "stream_options" not in completions.calls[1]
    assert "".join(chunk.delta_content for chunk in chunks) == "ok"


@pytest.mark.asyncio
async def test_astream_maps_rate_limit_error_to_retryable():
    request = httpx.Request("POST", "https://api.example.com/v1/chat/completions")
    error = RateLimitError(
        "rate limited",
        response=httpx.Response(429, request=request),
        body=None,
    )
    completions = _FakeCompletions([error])
    llm = await _make_llm(completions)

    with pytest.raises(RetryableLLMError) as exc_info:
        async for _ in llm.astream([{"role": "user", "content": "hi"}]):
            pass

    assert exc_info.value.status_code == 429


@pytest.mark.asyncio
async def test_astream_400_fallback_precedes_parameter_healing():
    tools = [{
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "read",
            "parameters": {"type": "object", "properties": {}},
        },
    }]
    completions = _FakeCompletions([
        _status_error(400, "tool_choice is not supported for this model"),
        _status_error(400, "tool_choice is not supported for this model"),
    ])
    llm = await _make_llm(completions)

    with pytest.raises(NonRetryableLLMError):
        async for _ in llm.astream(
            [{"role": "user", "content": "hi"}],
            tools=tools,
            tool_choice="required",
        ):
            pass

    assert len(completions.calls) == 2
    assert "stream_options" in completions.calls[0]
    assert "stream_options" not in completions.calls[1]
    assert completions.calls[1]["tool_choice"] == "required"
    assert llm._tool_choice_rejected is False


@pytest.mark.asyncio
async def test_astream_releases_slot_when_generator_closed_early():
    completions = _FakeCompletions([
        _FakeStream([_chunk(content="first"), _chunk(content="second")]),
    ])
    llm = await _make_llm(completions, max_concurrency=1)
    # 绕过分布式信号量，验证进程内信号量在生成器提前关闭时的 finally 释放
    llm._dist_semaphore = None
    assert llm._semaphore is not None

    agen = llm.astream([{"role": "user", "content": "hi"}])
    first = await agen.__anext__()
    assert first.delta_content == "first"
    assert llm._semaphore.locked() is True

    await agen.aclose()

    assert llm._semaphore.locked() is False


@pytest.mark.asyncio
async def test_invoke_omits_response_format_when_absent():
    # 严格网关(MiniMax等)见到 response_format 键即绑定对象字段,
    # null 会 400 "expr_path=response_format.type missing required parameter",
    # 故无格式约束时请求体不得出现该键
    completions = _FakeCompletions([_chat_response("ok")])
    llm = await _make_llm(completions)

    result = await llm.invoke([{"role": "user", "content": "ping"}])

    assert result["content"] == "ok"
    assert "response_format" not in completions.calls[0]


@pytest.mark.asyncio
async def test_invoke_keeps_response_format_when_given():
    completions = _FakeCompletions([_chat_response("{}")])
    llm = await _make_llm(completions)

    await llm.invoke(
        [{"role": "user", "content": "ping"}],
        response_format={"type": "json_object"},
    )

    assert completions.calls[0]["response_format"] == {"type": "json_object"}
