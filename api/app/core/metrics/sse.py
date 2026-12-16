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

"""SSE 连接、PubSub 池与缓存指标。"""
from prometheus_client import Counter, Gauge

# ---------------------------------------------------------------------------
# 1.SSE盘: 活跃连接数(list=会话列表流, chat=聊天流)
# ---------------------------------------------------------------------------
SSE_ACTIVE = Gauge(
    "sse_active_connections",
    "当前活跃SSE连接数(按流类型分)",
    ["type"],
    multiprocess_mode="livesum",
)

# ---------------------------------------------------------------------------
# 2.连接盘: Pub/Sub池与会话列表缓存
# ---------------------------------------------------------------------------
PUBSUB_POOL_ACCEPTING = Gauge(
    "pubsub_pool_accepting",
    "会话Pub/Sub多路复用池可接受订阅的worker数(正常=worker数,持续偏低=降级)",
    multiprocess_mode="livesum",
)

PUBSUB_POOL_SUBSCRIBERS = Gauge(
    "pubsub_pool_subscribers",
    "多路复用池当前订阅队列总数(跨worker求和)",
    multiprocess_mode="livesum",
)

CACHE_REQUESTS = Counter(
    "session_list_cache_requests_total",
    "会话列表缓存请求计数(按结果分: hit命中/miss未命中/disabled开关关/error降级)",
    ["result"],
)
