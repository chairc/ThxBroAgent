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

"""沙箱、交付、工具、Worker、A2A、Bot 预算与运行时 gauge 刷新。"""
from app.core.metrics.agent import AGENT_A2A_DELEGATION_BLOCKED, AGENT_ASYNC_TOOL, AGENT_DELIVERY_GUARD, AGENT_DELIVERY_SIGNAL, AGENT_TOOL_APPROVAL, AGENT_WORKER_SESSIONS
from app.core.metrics.automation import A2A_INBOUND_LEASE_EVENTS, A2A_INBOUND_RATE_LIMIT_FALLBACK, BOT_BUDGET_CONSUMED, BOT_BUDGET_EVENTS
from app.core.metrics.runtime import DB_POOL_CHECKED_OUT, DB_POOL_SIZE
from app.core.metrics.sandbox import SANDBOX_ACTIVE, SANDBOX_CREATE_DURATION, SANDBOX_HIBERNATED, SANDBOX_POOL_WARM
from app.core.metrics.sse import PUBSUB_POOL_ACCEPTING, PUBSUB_POOL_SUBSCRIBERS

def observe_a2a_lease_event(event: str) -> None:
    """记录一次 A2A 入站任务租约事件

    Args:
        event: 事件类型：claimed / taken_over / lost / timed_out
    """
    try:
        A2A_INBOUND_LEASE_EVENTS.labels(event=event).inc()
    except Exception:
        pass

def observe_a2a_rate_limit_fallback(reason: str) -> None:
    """记录一次 A2A 入站限流降级到进程内兜底

    Args:
        reason: 降级原因：redis_not_configured / redis_unavailable / budget_exceeded
    """
    try:
        A2A_INBOUND_RATE_LIMIT_FALLBACK.labels(reason=reason).inc()
    except Exception:
        pass

def observe_bot_budget_event(bot: str, mode: str, event: str) -> None:
    """Bot预算阈值事件：soft_exceeded / hard_blocked / hard_observed

    Args:
        bot: Bot 稳定标识（slug；空值归一为 "unknown"，避免产生空标签序列）
    """
    try:
        BOT_BUDGET_EVENTS.labels(bot=bot or "unknown", mode=mode, event=event).inc()
    except Exception:
        pass

def observe_bot_budget_consumed(bot: str, tokens: int, cost: float) -> None:
    """记录 Bot 预算的真实消耗

    Args:
        bot: Bot 稳定标识；空值归为 unknown
        tokens: 供应商侧 token 消耗量，大于 0 时记录
        cost: 供应商侧费用消耗，大于 0 时记录
    """
    try:
        bot_key = bot or "unknown"
        if tokens > 0:
            BOT_BUDGET_CONSUMED.labels(bot=bot_key, dimension="tokens").inc(tokens)
        if cost > 0:
            BOT_BUDGET_CONSUMED.labels(bot=bot_key, dimension="cost").inc(cost)
    except Exception:
        pass

def observe_delivery_guard(stage: str, result: str) -> None:
    """记录一次交付验收判定

    Args:
        stage: 交付阶段
        result: 判定结果或判废原因码
    """
    try:
        AGENT_DELIVERY_GUARD.labels(stage=stage, result=result).inc()
    except Exception:
        pass

def observe_delivery_signal(stage: str, signal: str) -> None:
    """记录一次交付漂移观测信号

    Args:
        stage: 交付阶段
        signal: 漂移信号标签
    """
    try:
        AGENT_DELIVERY_SIGNAL.labels(stage=stage, signal=signal).inc()
    except Exception:
        pass

def observe_async_tool(event: str) -> None:
    """记录一次异步工具挂起或回流唤醒事件

    Args:
        event: 事件类型标签
    """
    try:
        AGENT_ASYNC_TOOL.labels(event=event).inc()
    except Exception:
        pass

def observe_tool_approval(decision: str) -> None:
    """记录一次工具审批门禁决策

    Args:
        decision: 审批决策标签
    """
    try:
        AGENT_TOOL_APPROVAL.labels(decision=decision).inc()
    except Exception:
        pass

def observe_worker_session(event: str) -> None:
    """记录一次 Worker 派生会话生命周期事件

    Args:
        event: 事件类型标签
    """
    try:
        AGENT_WORKER_SESSIONS.labels(event=event).inc()
    except Exception:
        pass

def observe_a2a_delegation_blocked(reason: str) -> None:
    """记录一次 A2A 出站委派被拦截

    Args:
        reason: 拦截原因标签
    """
    try:
        AGENT_A2A_DELEGATION_BLOCKED.labels(reason=reason).inc()
    except Exception:
        pass

def sandbox_created(duration_seconds: float) -> None:
    """记录一次沙箱创建及其耗时

    Args:
        duration_seconds: 创建耗时（秒）
    """
    try:
        SANDBOX_CREATE_DURATION.observe(duration_seconds)
        SANDBOX_ACTIVE.inc()
    except Exception:
        pass

def sandbox_destroyed() -> None:
    """记录一个沙箱被销毁"""
    try:
        SANDBOX_ACTIVE.dec()
    except Exception:
        pass

def sandbox_hibernated() -> None:
    """记录一个沙箱进入休眠"""
    try:
        SANDBOX_ACTIVE.dec()
        SANDBOX_HIBERNATED.inc()
    except Exception:
        pass

def sandbox_woken() -> None:
    """记录一个休眠沙箱被唤醒"""
    try:
        SANDBOX_HIBERNATED.dec()
        SANDBOX_ACTIVE.inc()
    except Exception:
        pass

# ---------------------------------------------------------------------------
# 运行时状态采集(在/metrics被抓取时刷新——无后台任务,零常驻开销)
# ---------------------------------------------------------------------------
def refresh_runtime_gauges(runtime_gauges=None) -> None:
    """刷新需要主动查询的运行时gauge(pubsub池/预热池/DB池水位)

    Args:
        runtime_gauges: 运行时指标采集器(由装配层注入的基础设施适配器),
            需提供 pubsub_pool_status / sandbox_pool_warm / db_pool_status。
            未注入时跳过主动采集,避免共享模块反向依赖具体基础设施实现。
    """
    if runtime_gauges is None:
        return
    try:
        pubsub_status = runtime_gauges.pubsub_pool_status()
        if pubsub_status is not None:
            accepting, subscribers = pubsub_status
            PUBSUB_POOL_ACCEPTING.set(1 if accepting else 0)
            PUBSUB_POOL_SUBSCRIBERS.set(subscribers)
    except Exception:
        pass

    try:
        warm = runtime_gauges.sandbox_pool_warm()
        if warm is not None:
            SANDBOX_POOL_WARM.set(warm)
    except Exception:
        pass

    try:
        db_status = runtime_gauges.db_pool_status()
        if db_status is not None:
            size, checked_out = db_status
            DB_POOL_SIZE.set(size)
            DB_POOL_CHECKED_OUT.set(checked_out)
    except Exception:
        pass
