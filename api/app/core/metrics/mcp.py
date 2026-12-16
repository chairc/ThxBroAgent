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

"""MCP 调用、连接池、健康与熔断指标。"""
from prometheus_client import Counter, Gauge, Histogram

# ---------------------------------------------------------------------------
# 7.MCP盘: 连接池/调用/熔断(P2连接注册表埋点)
# ---------------------------------------------------------------------------
# status: ok(业务成功,含isError业务错误) / auth_expired / timeout /
#         circuit_open / busy(背压) / error(传输/未知异常)
MCP_INVOKE_TOTAL = Counter(
    "mcp_invoke_total",
    "MCP工具调用计数(按服务与结果分)",
    ["server", "status"],
)

MCP_INVOKE_DURATION = Histogram(
    "mcp_invoke_duration_seconds",
    "MCP工具调用耗时(秒,含排队等待)",
    ["server"],
    buckets=(0.1, 0.5, 1, 3, 5, 10, 30, 60, 120),
)

MCP_POOL_CONNECTIONS = Gauge(
    "mcp_pool_connections",
    "连接注册表活跃连接数(跨worker求和)",
    multiprocess_mode="livesum",
)

MCP_POOL_HEALTHY = Gauge(
    "mcp_pool_healthy",
    "连接注册表健康(已就绪)连接数(按服务分)",
    ["server"],
    multiprocess_mode="livesum",
)

MCP_CIRCUIT_STATE = Gauge(
    "mcp_circuit_state",
    "MCP服务熔断状态(0=closed,1=open,2=half_open,取各worker最大值)",
    ["server"],
    multiprocess_mode="max",
)

# E5探测侧健康: 每次MCP服务连接/工具清单探测的成因与结果(计数器,指标族mcp_server_health)
# cause(六值有界): none(健康) / auth(401-403鉴权失败) / unreachable(连接不可达或超时) /
#                  handshake(MCP握手或工具列表协议交互失败) / zero_tools(可达且握手成功但注册0工具) /
#                  unknown(未归类的连接异常)
# result(二值): ok(链路探测成功,含zero_tools) / failed(探测失败)
# 基数控制: server仅取配置内已注册服务名(与mcp_invoke_total一致),不携带user/session/url/tool维度;
# 排障口径: 按cause区分"该联系对方系统(handshake/zero_tools/unreachable)"还是"核对本地凭证(auth)"。
MCP_SERVER_HEALTH = Counter(
    "mcp_server_health_total",
    "MCP服务连接/工具清单探测结果计数(按服务/成因/结果分)",
    ["server", "cause", "result"],
)
