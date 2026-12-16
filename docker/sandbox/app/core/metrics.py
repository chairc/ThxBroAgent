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

"""
@Time    : 2026/08/22 15:40

@File    : metrics.py
"""
"""沙箱运行时指标定义(S1.5)

指标通过 /metrics 端点暴露(仅容器网络内可达,token中间件放行该前缀),
供 Prometheus 抓取,消除沙箱内部状态黑盒:
- 会话数/命令数: 资源治理水位观测
- 文件操作: 访问行为计量
- Python内核执行: 时延分布(预热效果验证)
"""
from prometheus_client import Counter, Gauge, Histogram

# 当前活跃Shell会话数(与会话上限配置配合告警)
SHELL_ACTIVE_SESSIONS = Gauge(
    "sandbox_shell_active_sessions",
    "当前活跃Shell会话数",
)

# Shell命令执行累计次数
SHELL_EXEC_TOTAL = Counter(
    "sandbox_shell_exec_total",
    "Shell命令执行累计次数",
)

# 文件操作累计次数(按操作类型分维)
FILE_OPS_TOTAL = Counter(
    "sandbox_file_ops_total",
    "文件操作累计次数",
    ["op"],
)

# Python内核脚本执行耗时分布(秒)
PYTHON_EXEC_DURATION = Histogram(
    "sandbox_python_exec_duration_seconds",
    "Python内核脚本执行耗时分布",
    buckets=(0.5, 1, 2, 5, 10, 30, 60, 120, 300, 600),
)
