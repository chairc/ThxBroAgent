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

"""MCP 相关观测函数。"""
from app.core.metrics.mcp import MCP_CIRCUIT_STATE, MCP_INVOKE_DURATION, MCP_INVOKE_TOTAL, MCP_POOL_CONNECTIONS, MCP_POOL_HEALTHY, MCP_SERVER_HEALTH

# ---------------------------------------------------------------------------
# MCP盘埋点辅助(连接注册表专用,失败静默——指标绝不阻断业务)
# ---------------------------------------------------------------------------
def observe_mcp_invoke(server: str, status: str, seconds: float) -> None:
    """记录一次 MCP 工具调用结果与耗时

    Args:
        server: MCP 服务名
        status: 调用结果标签
        seconds: 调用耗时（秒）
    """
    try:
        MCP_INVOKE_TOTAL.labels(server=server, status=status).inc()
        MCP_INVOKE_DURATION.labels(server=server).observe(seconds)
    except Exception:
        pass

def mcp_pool_connection_opened() -> None:
    """记录一个 MCP 连接池连接建立"""
    try:
        MCP_POOL_CONNECTIONS.inc()
    except Exception:
        pass

def mcp_pool_connection_closed() -> None:
    """记录一个 MCP 连接池连接关闭"""
    try:
        MCP_POOL_CONNECTIONS.dec()
    except Exception:
        pass

def mcp_pool_health_updated(server: str, healthy: bool) -> None:
    """更新 MCP 服务连接健康位

    Args:
        server: MCP 服务名
        healthy: True 时健康位加 1，False 时减 1
    """
    try:
        if healthy:
            MCP_POOL_HEALTHY.labels(server=server).inc()
        else:
            MCP_POOL_HEALTHY.labels(server=server).dec()
    except Exception:
        pass

def observe_mcp_server_health(server: str, cause: str, result: str) -> None:
    """记录一次 MCP 服务健康探测结果

    Args:
        server: MCP 服务名
        cause: 探测原因（有界枚举）
        result: 探测结果（有界枚举）
    """
    try:
        MCP_SERVER_HEALTH.labels(server=server, cause=cause, result=result).inc()
    except Exception:
        pass

def observe_mcp_circuit_state(server: str, state_value: int) -> None:
    """设置 MCP 服务熔断状态绝对值

    Args:
        server: MCP 服务名
        state_value: 熔断状态值，配合 max 聚合使用
    """
    try:
        MCP_CIRCUIT_STATE.labels(server=server).set(state_value)
    except Exception:
        pass
