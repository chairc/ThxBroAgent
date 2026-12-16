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

"""api 侧 Prometheus 指标

按指标域拆分定义与观测函数，本模块统一再导出，
外部继续通过 ``app.core.metrics`` / ``from app.core import metrics`` 引用。

多进程模型: uvicorn --workers 4, 每 worker 独立进程指标经
PROMETHEUS_MULTIPROC_DIR 共享目录聚合, /metrics 端点用 MultiProcessCollector 汇总输出。
"""
import logging

from app.core.metrics.sse import (
    SSE_ACTIVE,
    PUBSUB_POOL_ACCEPTING,
    PUBSUB_POOL_SUBSCRIBERS,
    CACHE_REQUESTS,
)
from app.core.metrics.authz import (
    AUTHZ_DENIALS,
    AUTHZ_PERMISSION_RESOLVE,
    AUTHZ_SNAPSHOT_CACHE,
)
from app.core.metrics.runtime import (
    TASKS_ACTIVE,
    DB_POOL_CHECKED_OUT,
    DB_POOL_SIZE,
)
from app.core.metrics.sandbox import (
    SANDBOX_CREATE_DURATION,
    SANDBOX_ACTIVE,
    SANDBOX_HIBERNATED,
    SANDBOX_POOL_WARM,
)
from app.core.metrics.llm import (
    LLM_SEMAPHORE_WAIT,
    LLM_RATE_LIMITED,
    AGENT_LLM_TIER_RESOLVED,
    AGENT_LLM_CONTEXT_TOKENS,
    _CONTEXT_TOKEN_AGENT_LABELS,
)
from app.core.metrics.mcp import (
    MCP_INVOKE_TOTAL,
    MCP_INVOKE_DURATION,
    MCP_POOL_CONNECTIONS,
    MCP_POOL_HEALTHY,
    MCP_CIRCUIT_STATE,
    MCP_SERVER_HEALTH,
)
from app.core.metrics.agent import (
    SESSION_LOCK_REJECTED,
    SESSION_LOCK_RENEWED,
    SESSION_LOCK_RENEW_FAILED,
    SESSION_LOCK_LOST,
    AGENT_QUEUE_ENQUEUED,
    AGENT_QUEUE_REJECTED,
    AGENT_QUEUE_DEPTH,
    AGENT_QUEUE_WAIT_SECONDS,
    AGENT_QUEUE_DISPATCHED,
    AGENT_QUEUE_EXPIRED,
    AGENT_QUEUE_CANCELED,
    AGENT_QUEUE_DISPATCH_FAILED,
    AGENT_QUEUE_RECOVERED,
    AGENT_QUEUE_CLAIM_CONFLICT,
    AGENT_A2A_DELEGATION_BLOCKED,
    AGENT_TOOL_PARALLEL_CALLS,
    AGENT_DELIVERY_GUARD,
    AGENT_DELIVERY_SIGNAL,
    AGENT_PLAN_DEGRADED,
    WATCHDOG_INTERVENTION,
    WATCHDOG_ASSESSMENT,
    AGENT_ASYNC_TOOL,
    AGENT_TOOL_APPROVAL,
    AGENT_WORKER_SESSIONS,
)
from app.core.metrics.automation import (
    AUTOMATION_WEBHOOK_REQUESTS,
    AUTOMATION_MCP_EVENTS,
    AUTOMATION_MCP_EVENT_SUBSCRIBERS,
    A2A_INBOUND_LEASE_EVENTS,
    A2A_INBOUND_RATE_LIMIT_FALLBACK,
    BOT_BUDGET_EVENTS,
    BOT_BUDGET_CONSUMED,
)
from app.core.metrics.observers import (
    sse_connected,
    sse_disconnected,
    observe_cache_result,
    task_started,
    task_finished,
    session_lock_rejected,
    session_lock_renewed,
    session_lock_renew_failed,
    session_lock_lost,
    observe_queue_enqueued,
    observe_queue_rejected,
    observe_queue_depth,
    observe_queue_wait,
    observe_queue_dispatched,
    observe_queue_expired,
    observe_queue_canceled,
    observe_queue_dispatch_failed,
    observe_queue_recovered,
    observe_queue_claim_conflict,
)
from app.core.metrics.observers_llm import (
    track_llm_semaphore,
    observe_llm_semaphore_wait,
    observe_llm_rate_limited,
    observe_llm_context_tokens,
)
from app.core.metrics.observers_mcp import (
    observe_mcp_invoke,
    mcp_pool_connection_opened,
    mcp_pool_connection_closed,
    mcp_pool_health_updated,
    observe_mcp_server_health,
    observe_mcp_circuit_state,
)
from app.core.metrics.observers_agent import (
    observe_a2a_lease_event,
    observe_a2a_rate_limit_fallback,
    observe_bot_budget_event,
    observe_bot_budget_consumed,
    observe_delivery_guard,
    observe_delivery_signal,
    observe_async_tool,
    observe_tool_approval,
    observe_worker_session,
    observe_a2a_delegation_blocked,
    sandbox_created,
    sandbox_destroyed,
    sandbox_hibernated,
    sandbox_woken,
    refresh_runtime_gauges,
)

logger = logging.getLogger(__name__)
