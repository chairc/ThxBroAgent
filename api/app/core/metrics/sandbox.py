#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""沙箱创建、活跃、休眠与预热池指标。"""
from prometheus_client import Gauge, Histogram

# ---------------------------------------------------------------------------
# 4.沙箱盘: 创建延迟与生命周期计数
# ---------------------------------------------------------------------------
SANDBOX_CREATE_DURATION = Histogram(
    "sandbox_create_duration_seconds",
    "沙箱创建耗时(秒,含池外冷创建路径)",
    buckets=(0.5, 1, 2, 5, 10, 20, 30, 60),
)

SANDBOX_ACTIVE = Gauge(
    "sandbox_active",
    "活跃(运行态)沙箱数",
    multiprocess_mode="livesum",
)

SANDBOX_HIBERNATED = Gauge(
    "sandbox_hibernated",
    "休眠(冻结)沙箱数",
    multiprocess_mode="livesum",
)

SANDBOX_POOL_WARM = Gauge(
    "sandbox_pool_warm",
    "预热池待命沙箱数",
    multiprocess_mode="livesum",
)
