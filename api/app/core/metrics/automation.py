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

"""自动化 Webhook/MCP 事件、A2A 入站与 Bot 预算指标。"""
from prometheus_client import Counter, Gauge

# ---------------------------------------------------------------------------
# 8quater.自动化webhook盘: Q4事件触发入口观测(按结果分)
# result: verified(签名通过并触发) / bad_signature / expired / not_found /
#         disabled / rate_limited(超限429) / filtered(Q4-C语义过滤跳过)
# ---------------------------------------------------------------------------
AUTOMATION_WEBHOOK_REQUESTS = Counter(
    "automation_webhook_requests_total",
    "自动化webhook触发请求计数(HMAC鉴权结果分布)",
    ["result"],
)

# Q4 mcp_event: MCP服务端推送事件处理结果(verified/method_filtered/keyword_filtered/
# quiet_hours/rate_limited/duplicate/filtered/disabled/error),支撑订阅链路排障
AUTOMATION_MCP_EVENTS = Counter(
    "automation_mcp_events_total",
    "自动化MCP事件触发处理计数(按结果)",
    ["result"],
)

# Q4 mcp_event常驻订阅器: desired=需要订阅的服务数 / connected=已建立会话的服务数
# (二者持续不等说明连接失败或在重连退避中,支撑订阅链路排障)
AUTOMATION_MCP_EVENT_SUBSCRIBERS = Gauge(
    "automation_mcp_event_subscribers",
    "MCP事件常驻订阅服务数(按状态: desired/connected)",
    ["state"],
    multiprocess_mode="livesum",
)

# ---------------------------------------------------------------------------
# U6 A2A 入站：数据库租约与限流降级观测
# event: claimed(首次领取) / taken_over(接管过期租约) / lost(心跳丢失) / timed_out
# reason: redis_unavailable / redis_not_configured
# ---------------------------------------------------------------------------
A2A_INBOUND_LEASE_EVENTS = Counter(
    "a2a_inbound_lease_total",
    "A2A入站任务租约事件计数",
    ["event"],
)

A2A_INBOUND_RATE_LIMIT_FALLBACK = Counter(
    "a2a_inbound_rate_limit_fallback_total",
    "A2A入站限流Redis不可用时进程内兜底计数",
    ["reason"],
)

# U7 Bot预算: 消耗累计(token/成本)与阈值事件
# mode: observe / enforce; event: soft_exceeded(会话软阈值) /
#        hard_blocked(硬上限真实中断) / hard_observed(observe下命中未中断)
BOT_BUDGET_EVENTS = Counter(
    "bot_budget_events_total",
    "Bot预算阈值事件计数(按Bot/执行模式/事件分)",
    ["bot", "mode", "event"],
)

BOT_BUDGET_CONSUMED = Counter(
    "bot_budget_consumed_total",
    "Bot预算消耗累计(按Bot/dimension=tokens/cost求和)",
    ["bot", "dimension"],
)
