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

"""LLM 非流式调用统一重试执行器行为测试。"""
import pytest

from app.infrastructure.external.llm import http_retry
from app.infrastructure.external.llm.exceptions import NonRetryableLLMError, RetryableLLMError


@pytest.mark.asyncio
async def test_invoke_with_retry_retries_retryable_error_until_success(monkeypatch):
    monkeypatch.setattr(http_retry, "_select_wait_strategy", lambda _: 0)
    attempts = 0

    async def invoke_once():
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            raise RetryableLLMError("transient", status_code=503)
        return {"content": "ok"}

    result = await http_retry.invoke_with_retry(invoke_once, max_retries=3)

    assert result == {"content": "ok"}
    assert attempts == 3


@pytest.mark.asyncio
async def test_invoke_with_retry_does_not_retry_non_retryable_error():
    attempts = 0

    async def invoke_once():
        nonlocal attempts
        attempts += 1
        raise NonRetryableLLMError("bad request", status_code=400)

    with pytest.raises(NonRetryableLLMError):
        await http_retry.invoke_with_retry(invoke_once, max_retries=5)

    assert attempts == 1
