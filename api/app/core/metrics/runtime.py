#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""任务数与数据库连接池指标。"""
from prometheus_client import Gauge

# ---------------------------------------------------------------------------
# 3.任务盘: Agent任务并发与会话锁
# ---------------------------------------------------------------------------
TASKS_ACTIVE = Gauge(
    "agent_tasks_active",
    "当前执行中的Agent任务数(跨worker求和)",
    multiprocess_mode="livesum",
)

# ---------------------------------------------------------------------------
# 5.DB盘: 连接池水位(checkout等待的间接观测——池满即等待)
# ---------------------------------------------------------------------------
DB_POOL_CHECKED_OUT = Gauge(
    "db_pool_checked_out",
    "SQLAlchemy池当前借出连接数(跨worker求和)",
    multiprocess_mode="livesum",
)

DB_POOL_SIZE = Gauge(
    "db_pool_size",
    "SQLAlchemy池配置容量(pool_size+overflow,跨worker求和)",
    multiprocess_mode="livesum",
)
