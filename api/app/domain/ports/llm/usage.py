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

"""LLM用量上报通道(供应商侧真实usage → 会话指标)

背景(Phase 0 可观测性):
- openai_llm此前丢弃response.usage,前缀缓存(KV-cache)命中率不可见;
  而Agent输入:输出token比极高(实测约50k:0.5k),缓存命中率直接决定TTFT与成本。
- 会话级归属通过ContextVar传递: AgentTaskRunner.invoke()入口设置sink,
  同一asyncio Task内所有嵌套LLM调用(planner/react/summarize/classify)自动携带,
  无需在LLM协议与调用链逐层增加参数(对BaseAgent/Flow零侵入)。

指标(经MetricsCollector记录,与tiktoken估算的llm_token_*_total互补):
- llm_usage_input_tokens / llm_usage_cached_tokens / llm_usage_output_tokens
- llm_ttft: 流式首内容token耗时(累计);快照派生llm_ttft_avg_seconds
- llm_usage_cache_hit_rate: cached/input(快照派生)

全链路静默降级: 未设置sink或上报异常均不影响LLM调用主流程。
"""
import logging
from contextvars import ContextVar
from dataclasses import dataclass, replace
from typing import Any, Callable, Optional, Protocol

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class LLMUsageStats:
    """单次LLM调用的供应商侧用量统计

    Attributes:
        prompt_tokens: 输入token总数(供应商计数)
        cached_tokens: 命中前缀缓存的输入token数(OpenAI: prompt_tokens_details.cached_tokens;
            DeepSeek: prompt_cache_hit_tokens,extract_usage统一兼容)
        completion_tokens: 输出token数
        ttft_seconds: 流式首内容token耗时;非流式调用为None
    """
    prompt_tokens: int = 0
    cached_tokens: int = 0
    completion_tokens: int = 0
    ttft_seconds: Optional[float] = None

    @property
    def cache_hit_rate(self) -> Optional[float]:
        """前缀缓存命中率(cached/prompt),无输入时为None"""
        if self.prompt_tokens <= 0:
            return None
        return self.cached_tokens / self.prompt_tokens


class _UsageMetrics(Protocol):
    """MetricsCollector的最小协议(结构化类型,避免反向依赖具体实现)"""

    def increment(self, name: str, value: int = 1) -> None:
        """累加一个用量指标

        Args:
            name: 指标名
            value: 增量，默认 1
        """
        ...

    def record_duration(self, name: str, seconds: float) -> None:
        """记录一个耗时指标

        Args:
            name: 指标名
            seconds: 耗时（秒）
        """
        ...


# 会话级用量sink: 任务入口设置,LLM适配层读取上报(ContextVar随asyncio Task传播)
_usage_sink: ContextVar[Optional[Callable[[LLMUsageStats], None]]] = ContextVar(
    "llm_usage_sink", default=None
)


def report_llm_usage(stats: LLMUsageStats) -> None:
    """上报一次 LLM 调用的供应商侧用量

    Args:
        stats: 用量统计对象
    """
    sink = _usage_sink.get()
    if sink is None:
        return
    try:
        sink(stats)
    except Exception as e:
        logger.debug(f"LLM usage reporting failed (degraded, ignored): {e}")


class llm_usage_scope:
    """任务级用量上报上下文: 把Task内所有LLM调用的用量转发到MetricsCollector

    用法:
        with llm_usage_scope(self._metrics):
            await flow.invoke(...)  # 内部所有LLM调用自动上报
    """

    def __init__(
            self,
            metrics: Optional[_UsageMetrics],
            extra_sink: Optional[Callable[[LLMUsageStats], None]] = None,
    ) -> None:
        self._metrics = metrics
        # U7: 额外sink(如Bot预算追踪器)；与metrics互不影响，异常各自降级
        self._extra_sink = extra_sink

    def __enter__(self) -> "llm_usage_scope":
        self._token = _usage_sink.set(self._on_usage)
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        _usage_sink.reset(self._token)

    def _on_usage(self, stats: LLMUsageStats) -> None:
        if self._extra_sink is not None:
            try:
                self._extra_sink(stats)
            except Exception as e:
                logger.debug(f"LLM usage extension sink failed (degraded, ignored): {e}")
        metrics = self._metrics
        if metrics is None:
            return
        metrics.increment("llm_usage_input_tokens", stats.prompt_tokens)
        metrics.increment("llm_usage_cached_tokens", stats.cached_tokens)
        metrics.increment("llm_usage_output_tokens", stats.completion_tokens)
        if stats.ttft_seconds is not None:
            metrics.increment("llm_ttft_count")
            metrics.record_duration("llm_ttft", stats.ttft_seconds)


def with_ttft(stats: LLMUsageStats, ttft_seconds: Optional[float]) -> LLMUsageStats:
    """为用量统计补充首 token 耗时

    Args:
        stats: 原始用量统计
        ttft_seconds: 首 token 耗时（秒）；None 时原样返回

    Returns:
        LLMUsageStats: 补充 TTFT 后的统计
    """
    if ttft_seconds is None:
        return stats
    return replace(stats, ttft_seconds=ttft_seconds)


def extract_usage(usage: Any) -> LLMUsageStats:
    """从OpenAI SDK usage对象提取用量(兼容DeepSeek扩展字段)

    缓存字段兼容:
    - OpenAI: usage.prompt_tokens_details.cached_tokens
    - DeepSeek: usage.prompt_cache_hit_tokens(命中前缀缓存的输入token)

    Args:
        usage: SDK响应的usage对象;None(部分网关缺省)返回全零统计
    """
    if usage is None:
        return LLMUsageStats()
    prompt_tokens = getattr(usage, "prompt_tokens", 0) or 0
    completion_tokens = getattr(usage, "completion_tokens", 0) or 0
    cached_tokens = 0
    details = getattr(usage, "prompt_tokens_details", None)
    if details is not None:
        cached_tokens = getattr(details, "cached_tokens", 0) or 0
    if not cached_tokens:
        cached_tokens = getattr(usage, "prompt_cache_hit_tokens", 0) or 0
    return LLMUsageStats(
        prompt_tokens=prompt_tokens,
        cached_tokens=cached_tokens,
        completion_tokens=completion_tokens,
    )
