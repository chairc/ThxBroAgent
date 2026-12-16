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

"""LLM 信号量、限流、模型分级与上下文 token 指标。"""
from prometheus_client import Counter, Histogram

# ---------------------------------------------------------------------------
# 6.LLM盘: 信号量排队与限流
# ---------------------------------------------------------------------------
LLM_SEMAPHORE_WAIT = Histogram(
    "llm_semaphore_wait_seconds",
    "LLM并发信号量acquire等待时长(秒,按调用类型分)",
    ["op"],
    buckets=(0.1, 0.5, 1, 3, 5, 10, 15, 30, 60),
)

LLM_RATE_LIMITED = Counter(
    "llm_rate_limited_total",
    "LLM上游429限流次数(触发tenacity重试)",
    ["op"],
)

# E1快慢分级: 轻量任务档位解析计数(tier=fast/planner/main/none)
# 分级是否真正生效 = rate(agent_llm_tier_resolved_total{tier="fast"}) > 0;
# tier=planner/main 持续增长即说明快档未配置或不可用,分级退化。
AGENT_LLM_TIER_RESOLVED = Counter(
    "agent_llm_tier_resolved_total",
    "轻量任务LLM档位解析计数(按实际命中档位)",
    ["tier"],
)

# E4上下文瘦身: 单次LLM调用的上下文token规模(上下文组装完成、调用上游之前埋点)
# 取值口径: agent为代码内有限枚举(planner/react/base),避免会话/模型等高基数标签。
# 均值 = rate(_sum)/rate(_count); 分位 = histogram_quantile(q, rate(_bucket[窗口]));
# 峰值口径 = histogram_quantile(0.99, ...) 作P99代理(直方图不保留逐点最大值,
# 需严格max时另行比对P99前后变化,不引入按会话打点的Gauge以免高基数)。
AGENT_LLM_CONTEXT_TOKENS = Histogram(
    "agent_llm_context_tokens",
    "单次LLM调用上下文token规模(调用前按当前记忆估算)",
    ["agent"],
    buckets=(1000, 2000, 4000, 8000, 16000, 24000, 32000, 48000, 64000, 96000, 128000, 200000),
)

# 上下文token规模标签白名单: 仅代码内定义的agent名,未知名统一归base(有界标签)
_CONTEXT_TOKEN_AGENT_LABELS = frozenset({"planner", "react"})
