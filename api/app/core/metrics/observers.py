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

"""SSE、缓存、任务、会话锁与排队的观测函数。"""
from app.core.metrics.agent import AGENT_QUEUE_CANCELED, AGENT_QUEUE_CLAIM_CONFLICT, AGENT_QUEUE_DEPTH, AGENT_QUEUE_DISPATCHED, AGENT_QUEUE_DISPATCH_FAILED, AGENT_QUEUE_ENQUEUED, AGENT_QUEUE_EXPIRED, AGENT_QUEUE_RECOVERED, AGENT_QUEUE_REJECTED, AGENT_QUEUE_WAIT_SECONDS, SESSION_LOCK_LOST, SESSION_LOCK_REJECTED, SESSION_LOCK_RENEWED, SESSION_LOCK_RENEW_FAILED
from app.core.metrics.runtime import TASKS_ACTIVE
from app.core.metrics.sse import CACHE_REQUESTS, SSE_ACTIVE

# ---------------------------------------------------------------------------
# 采集辅助函数(埋点专用,失败静默——指标绝不阻断业务)
# ---------------------------------------------------------------------------
def sse_connected(stream_type: str) -> None:
    """记录一次 SSE 连接建立

    Args:
        stream_type: 流类型标签，如 chat、sessions
    """
    try:
        SSE_ACTIVE.labels(type=stream_type).inc()
    except Exception:
        pass

def sse_disconnected(stream_type: str) -> None:
    """记录一次 SSE 连接断开

    Args:
        stream_type: 流类型标签，如 chat、sessions
    """
    try:
        SSE_ACTIVE.labels(type=stream_type).dec()
    except Exception:
        pass

def observe_cache_result(result: str) -> None:
    """记录一次缓存查询结果

    Args:
        result: 结果标签：hit / miss / disabled / error
    """
    try:
        CACHE_REQUESTS.labels(result=result).inc()
    except Exception:
        pass

def task_started() -> None:
    """记录一个 Agent 任务开始执行"""
    try:
        TASKS_ACTIVE.inc()
    except Exception:
        pass

def task_finished() -> None:
    """记录一个 Agent 任务结束"""
    try:
        TASKS_ACTIVE.dec()
    except Exception:
        pass

def session_lock_rejected() -> None:
    """记录一次会话锁获取被拒绝"""
    try:
        SESSION_LOCK_REJECTED.inc()
    except Exception:
        pass

def session_lock_renewed() -> None:
    """记录一次会话锁续期成功"""
    try:
        SESSION_LOCK_RENEWED.inc()
    except Exception:
        pass

def session_lock_renew_failed() -> None:
    """记录一次会话锁续期失败"""
    try:
        SESSION_LOCK_RENEW_FAILED.inc()
    except Exception:
        pass

def session_lock_lost() -> None:
    """记录一次会话锁丢失（可能被其他副本抢占）"""
    try:
        SESSION_LOCK_LOST.inc()
    except Exception:
        pass

def observe_queue_enqueued() -> None:
    """记录一条排队消息成功入队"""
    try:
        AGENT_QUEUE_ENQUEUED.inc()
    except Exception:
        pass

def observe_queue_rejected(dimension: str) -> None:
    """记录一次入队超限拒绝

    Args:
        dimension: 超限维度：session / user / global
    """
    try:
        AGENT_QUEUE_REJECTED.labels(dimension=dimension).inc()
    except Exception:
        pass

def observe_queue_depth(total: int) -> None:
    """更新当前排队消息总数

    Args:
        total: 当前队列深度，负数按 0 处理
    """
    try:
        AGENT_QUEUE_DEPTH.set(max(int(total), 0))
    except Exception:
        pass

def observe_queue_wait(seconds: float) -> None:
    """记录一条消息的排队等待时长

    Args:
        seconds: 等待秒数，负数按 0 处理
    """
    try:
        AGENT_QUEUE_WAIT_SECONDS.observe(max(seconds, 0.0))
    except Exception:
        pass

def observe_queue_dispatched() -> None:
    """记录一条排队消息被成功派发"""
    try:
        AGENT_QUEUE_DISPATCHED.inc()
    except Exception:
        pass

def observe_queue_expired() -> None:
    """记录一条排队消息因超时过期"""
    try:
        AGENT_QUEUE_EXPIRED.inc()
    except Exception:
        pass

def observe_queue_canceled() -> None:
    """记录一条排队消息被取消"""
    try:
        AGENT_QUEUE_CANCELED.inc()
    except Exception:
        pass

def observe_queue_dispatch_failed(reason: str) -> None:
    """记录一次排队消息派发失败

    Args:
        reason: 失败原因：busy / attempts / error
    """
    try:
        AGENT_QUEUE_DISPATCH_FAILED.labels(reason=reason).inc()
    except Exception:
        pass

def observe_queue_recovered() -> None:
    """记录一次排队消息恢复派发"""
    try:
        AGENT_QUEUE_RECOVERED.inc()
    except Exception:
        pass

def observe_queue_claim_conflict() -> None:
    """记录一次排队消息认领冲突"""
    try:
        AGENT_QUEUE_CLAIM_CONFLICT.inc()
    except Exception:
        pass
