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

"""LLM HTTP 适配器共享的重试与超时常量。

集中定义可重试状态码、退避策略与看门狗裕量，供 OpenAI / Anthropic /
Gemini 适配器复用。
"""
from tenacity import (
    RetryCallState,
    wait_exponential,
)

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


__all__ = [name for name in globals() if name.startswith("_")]
