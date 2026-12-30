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

"""E5 MCP per-server 健康与延迟采集(进程内排障视图)

口径说明(排障优先,不做装饰性数字):
- 调用结果按 status(ok/timeout/error/auth_expired/busy/circuit_open)分别累计,
  失败率口径 = 非ok / 总调用;
- 延迟取最近 _LATENCY_WINDOW 次调用的窗口值,同时给出 avg/p95/max ——
  排障看尾部(p95/max),不看进程生命周期平均;
- 连接健康由连接Owner状态回调驱动,与调用结果分开记录(建连失败无调用耗时);
- 最近一次失败保留 status/时间/摘要,用于定位"是超时、凭证失效还是熔断";
- 计数为进程内(每副本各自统计),跨副本聚合以 Prometheus 指标
  (mcp_invoke_total/mcp_invoke_duration_seconds/mcp_pool_health)为准。
"""
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Deque, Dict, List, Optional

# 延迟窗口大小(尾部分位数样本量,50足够度量p95且内存恒定)
_LATENCY_WINDOW = 50
# 失败摘要截断长度(防日志/响应体膨胀)
_ERROR_SUMMARY_MAX = 200
# 连续失败达到该值判定降级(与熔断阈值无关,仅状态展示口径)
_DEGRADED_CONSECUTIVE_FAILURES = 3

STATE_OK = "ok"
STATE_DEGRADED = "degraded"
STATE_UNREACHABLE = "unreachable"
STATE_CIRCUIT_OPEN = "circuit_open"
STATE_UNKNOWN = "unknown"


@dataclass
class _ServerState:
    """单服务累计状态(仅进程内)"""
    calls_total: int = 0
    calls_failed: int = 0
    status_counts: Dict[str, int] = field(default_factory=dict)
    latencies: Deque[float] = field(default_factory=lambda: deque(maxlen=_LATENCY_WINDOW))
    last_ok_at: Optional[float] = None
    last_failure_at: Optional[float] = None
    last_ok_seq: int = 0
    last_failure_seq: int = 0
    last_failure_status: Optional[str] = None
    last_failure_message: Optional[str] = None
    consecutive_failures: int = 0
    connection_healthy: Optional[bool] = None
    connection_changed_at: Optional[float] = None
    tool_count: Optional[int] = None
    tools_updated_at: Optional[float] = None


class MCPServerHealthTracker:
    """per-server 健康与延迟采集器(纯内存,无外部依赖,可直接单测)"""

    def __init__(self, window: int = _LATENCY_WINDOW) -> None:
        self._window = window
        self._states: Dict[str, _ServerState] = {}
        self._seq = 0  # 调用序号(时间戳精度不足时用于判定成功/失败先后)

    def _state(self, server_name: str) -> _ServerState:
        state = self._states.get(server_name)
        if state is None:
            state = _ServerState(latencies=deque(maxlen=self._window))
            self._states[server_name] = state
        return state

    def record_invoke(
        self,
        server_name: str,
        status: str,
        seconds: Optional[float] = None,
        message: Optional[str] = None,
    ) -> None:
        """记录一次 MCP 工具调用结果

        Args:
            server_name: MCP 服务名
            status: 调用状态，ok 表示成功
            seconds: 耗时（秒）
            message: 失败信息
        """
        state = self._state(server_name)
        now = time.time()
        self._seq += 1
        state.calls_total += 1
        state.status_counts[status] = state.status_counts.get(status, 0) + 1
        if seconds is not None and seconds >= 0:
            state.latencies.append(seconds)
        if status == "ok":
            state.last_ok_at = now
            state.last_ok_seq = self._seq
            state.consecutive_failures = 0
            return
        state.calls_failed += 1
        state.consecutive_failures += 1
        state.last_failure_at = now
        state.last_failure_seq = self._seq
        state.last_failure_status = status
        if message:
            state.last_failure_message = message[:_ERROR_SUMMARY_MAX]

    def record_connection(self, server_name: str, healthy: bool) -> None:
        """记录 MCP 连接健康变化

        Args:
            server_name: MCP 服务名
            healthy: 是否健康
        """
        state = self._state(server_name)
        state.connection_healthy = healthy
        state.connection_changed_at = time.time()
        if not healthy:
            state.tools_updated_at = state.connection_changed_at

    def record_tools(self, server_name: str, tool_count: int) -> None:
        """记录服务最近一次可用工具数

        Args:
            server_name: MCP 服务名
            tool_count: 工具数量
        """
        state = self._state(server_name)
        state.tool_count = tool_count
        state.tools_updated_at = time.time()

    def known_servers(self) -> List[str]:
        """已产生过健康数据的服务名"""
        return list(self._states.keys())

    def snapshot(
        self,
        server_name: str,
        circuit_state: Optional[str] = None,
        registered: bool = False,
        max_concurrency: Optional[int] = None,
    ) -> Dict[str, Any]:
        """输出单个 MCP 服务的健康快照

        Args:
            server_name: MCP 服务名
            circuit_state: 熔断状态
            registered: 是否已注册
            max_concurrency: 最大并发数

        Returns:
            dict: 健康快照
        """
        state = self._states.get(server_name) or _ServerState(
            latencies=deque(maxlen=self._window)
        )
        latencies = sorted(state.latencies)
        count = len(latencies)
        success_rate = None
        if state.calls_total:
            success_rate = round(
                (state.calls_total - state.calls_failed) / state.calls_total, 4
            )
        return {
            "server_name": server_name,
            "registered": registered,
            "state": self._derive_state(state, circuit_state),
            "connection_healthy": state.connection_healthy,
            "connection_changed_at": state.connection_changed_at,
            "circuit_state": circuit_state,
            "calls_total": state.calls_total,
            "calls_failed": state.calls_failed,
            "success_rate": success_rate,
            "consecutive_failures": state.consecutive_failures,
            "status_counts": dict(state.status_counts),
            "avg_latency_ms": round(sum(latencies) / count * 1000, 1) if count else None,
            "p95_latency_ms": round(latencies[_percentile_index(count)] * 1000, 1) if count else None,
            "max_latency_ms": round(latencies[-1] * 1000, 1) if count else None,
            "sample_count": count,
            "last_ok_at": state.last_ok_at,
            "last_failure_at": state.last_failure_at,
            "last_failure_status": state.last_failure_status,
            "last_failure_message": state.last_failure_message,
            "tool_count": state.tool_count,
            "max_concurrency": max_concurrency,
        }

    @staticmethod
    def _derive_state(state: _ServerState, circuit_state: Optional[str]) -> str:
        """状态推导: 熔断 > 连接不可用 > 最近失败/连续失败降级 > ok > 未知"""
        if circuit_state == "open":
            return STATE_CIRCUIT_OPEN
        if state.connection_healthy is False:
            return STATE_UNREACHABLE
        if state.calls_total == 0:
            return STATE_UNKNOWN
        # 最近一次调用失败(失败序号在成功之后)或连续失败达阈值 → 降级
        if state.last_failure_seq > state.last_ok_seq:
            return STATE_DEGRADED
        if state.consecutive_failures >= _DEGRADED_CONSECUTIVE_FAILURES:
            return STATE_DEGRADED
        if state.last_ok_at is not None:
            return STATE_OK
        return STATE_UNKNOWN


def _percentile_index(count: int, percentile: float = 0.95) -> int:
    """升序样本的p95下标(向上取整,越界收敛到末位)"""
    index = int(count * percentile + 0.9999) - 1
    return min(max(index, 0), count - 1)
