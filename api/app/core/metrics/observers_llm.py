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

"""LLM 相关观测函数。"""
import time
from contextlib import asynccontextmanager
from app.core.metrics.llm import AGENT_LLM_CONTEXT_TOKENS, LLM_RATE_LIMITED, LLM_SEMAPHORE_WAIT, _CONTEXT_TOKEN_AGENT_LABELS

@asynccontextmanager
async def track_llm_semaphore(op: str, semaphore):
    """包裹一次 LLM 并发信号量的获取与释放，并记录等待时长

    Args:
        op: 调用类型标签
        semaphore: 并发信号量；为 None 时直通且不计量

    Yields:
        None: 上下文执行体。
    """
    if semaphore is None:
        yield
        return
    start = time.monotonic()
    await semaphore.acquire()
    try:
        LLM_SEMAPHORE_WAIT.labels(op=op).observe(time.monotonic() - start)
    except Exception:
        pass
    try:
        yield
    finally:
        semaphore.release()

def observe_llm_semaphore_wait(op: str, seconds: float) -> None:
    """记录一次 LLM 信号量等待时长

    Args:
        op: 调用类型标签
        seconds: 等待秒数
    """
    try:
        LLM_SEMAPHORE_WAIT.labels(op=op).observe(seconds)
    except Exception:
        pass

def observe_llm_rate_limited(op: str) -> None:
    """记录一次 LLM 调用被限流

    Args:
        op: 调用类型标签
    """
    try:
        LLM_RATE_LIMITED.labels(op=op).inc()
    except Exception:
        pass

def observe_llm_context_tokens(agent: str, tokens: int) -> None:
    """记录一次 LLM 调用前的上下文 token 规模

    Args:
        agent: 调用方标识；非 planner/react 归为 base
        tokens: 上下文 token 数，非负整数，否则忽略
    """
    if not isinstance(tokens, int) or tokens < 0:
        return
    label = agent if agent in _CONTEXT_TOKEN_AGENT_LABELS else "base"
    try:
        AGENT_LLM_CONTEXT_TOKENS.labels(agent=label).observe(tokens)
    except Exception:
        pass
