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

"""MCP韧性组件——熔断器纯状态机(单一职责,无IO依赖,可独立单测)

状态语义(经典三态):
- CLOSED:   正常放行;连续失败达阈值后跳OPEN
- OPEN:     快速失败(不占用任务时间与下游压力);经过recovery窗口后跳HALF_OPEN
- HALF_OPEN: 放行单个探测请求;成功回CLOSED,失败回OPEN

计数口径(由调用方MCPConnectionRegistry约定):
- 仅传输级/超时/未知异常计为失败(record_failure);
- 工具业务错误(isError结果,如参数校验失败/业务拒绝)不计入——服务本身健康;
- AUTH_EXPIRED不计入——属凭证链问题,由令牌轮换自愈路径处理。
"""
import time
from enum import Enum
from typing import Callable


class CircuitState(str, Enum):
    """熔断器状态"""
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


# Gauge导出的数值语义(指标mcp_circuit_state取值)
CIRCUIT_STATE_GAUGE_VALUE = {
    CircuitState.CLOSED: 0,
    CircuitState.OPEN: 1,
    CircuitState.HALF_OPEN: 2,
}


class CircuitBreaker:
    """单服务熔断器(进程内实例,按server_name键控于注册表)"""

    def __init__(
        self,
        failure_threshold: int = 5,
        recovery_seconds: float = 30.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """
        Args:
            failure_threshold: 连续失败此次数后熔断(OPEN)
            recovery_seconds: OPEN状态持续时间,到期后放行半开探测
            clock: 时间源(默认monotonic,测试可注入固定时钟)
        """
        self._failure_threshold = max(1, failure_threshold)
        self._recovery_seconds = max(0.0, recovery_seconds)
        self._clock = clock
        self._state = CircuitState.CLOSED
        self._consecutive_failures = 0
        self._opened_at = 0.0

    @property
    def state(self) -> CircuitState:
        """当前状态(OPEN到期时惰性迁移到HALF_OPEN)"""
        if (
            self._state == CircuitState.OPEN
            and self._clock() - self._opened_at >= self._recovery_seconds
        ):
            self._state = CircuitState.HALF_OPEN
        return self._state

    def allow_request(self) -> bool:
        """是否放行本次请求(CLOSED/HALF_OPEN放行,OPEN快速失败)"""
        return self.state != CircuitState.OPEN

    def record_success(self) -> None:
        """记录成功: 任意状态重置回CLOSED(半开探测成功即恢复)"""
        self._consecutive_failures = 0
        self._state = CircuitState.CLOSED

    def record_failure(self) -> None:
        """记录失败: CLOSED累计至阈值跳OPEN;HALF_OPEN(探测失败)直接回OPEN"""
        if self._state == CircuitState.HALF_OPEN:
            self._trip_open()
            return
        self._consecutive_failures += 1
        if self._consecutive_failures >= self._failure_threshold:
            self._trip_open()

    def _trip_open(self) -> None:
        self._state = CircuitState.OPEN
        self._opened_at = self._clock()
        self._consecutive_failures = 0
