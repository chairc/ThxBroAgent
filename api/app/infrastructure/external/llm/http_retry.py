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

"""LLM HTTP 适配器共享的重试策略与执行辅助。

集中定义可重试状态码、退避策略与看门狗裕量，并提供非流式调用的统一重试执行器，
供 OpenAI / Anthropic / Gemini 适配器复用。
"""
from typing import Any, Awaitable, Callable, Optional

from tenacity import (
    AsyncRetrying,
    RetryCallState,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from app.domain.ports.llm.exceptions import RetryableLLMError

# 可重试的 HTTP 状态码：限流与服务端瞬时错误
_RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}

_SERVICE_UNAVAILABLE_CODES = {502, 503}

_SERVICE_UNAVAILABLE_BACKOFF = dict(multiplier=2, min=2, max=30)

_DEFAULT_BACKOFF = dict(multiplier=1, min=1, max=10)

_WATCHDOG_TIMEOUT_MARGIN_SECONDS = 60


def _select_wait_strategy(retry_state: RetryCallState) -> float:
    """根据异常状态码选择退避等待时间

    502/503（服务不可用）: 指数退避 2s→4s→8s→16s→30s，给服务端充分恢复时间。
    其他可重试错误（429/500/504/超时）: 指数退避 1s→2s→4s→8s→10s，快速重试。

    批次50根因: 会话f5c52cb2因503服务过载，原3次重试(max=8s)总等待~7s不足以等待服务恢复。
    """
    outcome = retry_state.outcome
    if outcome and outcome.failed:
        exc = outcome.exception()
        status_code = getattr(exc, "status_code", None)
        if status_code in _SERVICE_UNAVAILABLE_CODES:
            return wait_exponential(**_SERVICE_UNAVAILABLE_BACKOFF)(retry_state)
    return wait_exponential(**_DEFAULT_BACKOFF)(retry_state)


async def invoke_with_retry(
        invoke_once: Callable[[], Awaitable[Any]],
        max_retries: int,
        wait_strategy: Optional[Callable[[RetryCallState], float]] = None,
) -> Any:
    """在统一重试策略下执行非流式 LLM 调用

    仅对 `RetryableLLMError` 重试，重试等待按 `wait_strategy`（默认
    `_select_wait_strategy`）选择退避曲线；不可重试错误与最终失败原样抛出，
    由调用方决定降级语义。

    Args:
        invoke_once: 单次调用协程工厂（每次重试重新构造）
        max_retries: 最大尝试次数
        wait_strategy: 可选退避策略覆盖（测试可注入零等待）

    Returns:
        单次调用返回值
    """
    result: Any = None
    async for attempt in AsyncRetrying(
        retry=retry_if_exception_type(RetryableLLMError),
        stop=stop_after_attempt(max_retries),
        wait=wait_strategy or _select_wait_strategy,
        reraise=True,
    ):
        with attempt:
            result = await invoke_once()
    return result


__all__ = [name for name in globals() if name.startswith("_")] + ["invoke_with_retry"]
