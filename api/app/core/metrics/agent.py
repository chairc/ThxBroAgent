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

"""会话锁、排队、A2A、工具、交付、计划、Worker 与看门狗指标。"""
from prometheus_client import Counter, Gauge, Histogram

SESSION_LOCK_REJECTED = Counter(
    "agent_session_lock_rejected_total",
    "会话级并发锁拒绝次数(同会话并发聊天被拒)",
)

# P1-4 会话锁加固: 续期与丢失(加固关闭时不产生序列)
SESSION_LOCK_RENEWED = Counter(
    "agent_session_lock_renewed_total",
    "会话锁续期成功次数",
)

SESSION_LOCK_RENEW_FAILED = Counter(
    "agent_session_lock_renew_failed_total",
    "会话锁续期失败次数(Redis异常或比对失败)",
)

SESSION_LOCK_LOST = Counter(
    "agent_session_lock_lost_total",
    "会话锁确认丢失且重抢失败次数(本轮将被中止)",
)

# ---------------------------------------------------------------------------
# 3bis.排队执行盘: P1-3 同会话追问排队(P1-3开关开启时才有序列产生)
# 关闭态不创建任何 label 序列(埋点函数只在开关开启路径调用)。
# ---------------------------------------------------------------------------
AGENT_QUEUE_ENQUEUED = Counter(
    "agent_queue_enqueued_total",
    "同会话排队消息入队成功计数",
)

AGENT_QUEUE_REJECTED = Counter(
    "agent_queue_rejected_total",
    "排队消息超限拒绝计数(按维度)",
    ["dimension"],
)

AGENT_QUEUE_DEPTH = Gauge(
    "agent_queue_depth",
    "本副本可见的排队活跃行数(queued|claimed|running,跨worker求和)",
    multiprocess_mode="livesum",
)

AGENT_QUEUE_WAIT_SECONDS = Histogram(
    "agent_queue_wait_seconds",
    "排队等待时长(入队到开始执行,秒)",
    buckets=(1, 5, 15, 30, 60, 120, 300, 600, 1200, 1800),
)

AGENT_QUEUE_DISPATCHED = Counter(
    "agent_queue_dispatched_total",
    "排队消息成功开始执行计数",
)

AGENT_QUEUE_EXPIRED = Counter(
    "agent_queue_expired_total",
    "排队消息超过TTL未执行计数",
)

AGENT_QUEUE_CANCELED = Counter(
    "agent_queue_canceled_total",
    "排队消息被取消计数",
)

AGENT_QUEUE_DISPATCH_FAILED = Counter(
    "agent_queue_dispatch_failed_total",
    "排队派发失败计数(按原因)",
    ["reason"],
)

AGENT_QUEUE_RECOVERED = Counter(
    "agent_queue_recovered_total",
    "执行者丢失后回收的排队行计数",
)

AGENT_QUEUE_CLAIM_CONFLICT = Counter(
    "agent_queue_claim_conflict_total",
    "派发前置校验或抢锁冲突计数",
)

# Q3 Bot治理: A2A出站委派拦截计数(reason=auth_unconfigured/depth_exceeded)
# 部署后验收: 未配置鉴权的服务委派时该计数器递增且调用未发出
AGENT_A2A_DELEGATION_BLOCKED = Counter(
    "agent_a2a_delegation_blocked_total",
    "A2A出站委派拦截计数(按拦截原因)",
    ["reason"],
)

# ---------------------------------------------------------------------------
# 6bis.工具执行盘: E2并行深化利用率观测(BaseAgent 3阶段并行路径埋点)
# mode: parallel(进入并行组) / serial(串行组:状态隔离与写操作)
# 并行利用率 = rate(agent_tool_parallel_calls_total{mode="parallel"})
#              / rate(agent_tool_parallel_calls_total) 在Grafana/PromQL计算
# ---------------------------------------------------------------------------
AGENT_TOOL_PARALLEL_CALLS = Counter(
    "agent_tool_parallel_calls_total",
    "工具调用执行模式计数(并行组/串行组)",
    ["mode"],
)

# ---------------------------------------------------------------------------
# 8.交付防线盘: 最终交付验收与漂移观测(交付验收器埋点)
# result: delivered(验收通过) / empty / shell_command / command_blob /
#         inline_script / repetition(各判废原因,有界集合)
# signal: 观测信号(仅计数不拦截,新漂移形态预警): code_fence_heavy /
#         base64_heavy / trace_heavy
# ---------------------------------------------------------------------------
AGENT_DELIVERY_GUARD = Counter(
    "agent_delivery_guard_total",
    "最终交付验收判定计数(按阶段与结果分)",
    ["stage", "result"],
)

AGENT_DELIVERY_SIGNAL = Counter(
    "agent_delivery_signal_total",
    "交付漂移观测信号(仅计数不拦截,新形态预警)",
    ["stage", "signal"],
)

# ---------------------------------------------------------------------------
# 8bis.规划质量盘: 计划创建降级观测(planner JSON解析失败兜底路径埋点,
# 会话取证d141/cfae: 降级计划流入会话列表仅显"任务处理",需暴露降级率供治理)
# ---------------------------------------------------------------------------
AGENT_PLAN_DEGRADED = Counter(
    "agent_plan_degraded_total",
    "计划创建降级次数(JSON解析失败走单步兜底,持续升高需排查planner输出格式)",
)

# ---------------------------------------------------------------------------
# 8bis2.回复语言盘: 最终交付语言判定与纠偏观测
# result: match(语言匹配) / mismatch(不匹配) / rewritten(重写成功) /
#         rewrite_failed(重写失败保留原文) / skipped(未登记语言或关闭开关)
# ---------------------------------------------------------------------------
AGENT_REPLY_LANGUAGE = Counter(
    "agent_reply_language_total",
    "最终交付回复语言判定计数(按工作语言与结果分)",
    ["language", "result"],
)

# ---------------------------------------------------------------------------
# 8ter.Watchdog盘: 进展监督介入观测(Q1规则层+语义层埋点)# level: none(评估通过) / reprompt(建议修正); verdict: 语义判定或rule_only
# ---------------------------------------------------------------------------
WATCHDOG_INTERVENTION = Counter(
    "watchdog_intervention_total",
    "Watchdog进展监督评估计数(按介入级别与语义判定分)",
    ["level", "verdict"],
)

# 评估总数(命中率分母): 观察未介入同样计数,命中率=watchdog_intervention_total
# / watchdog_assessment_total(同标签口径聚合);verdict额外含rule_miss(规则未命中)
# 与error(评估异常静默放行),level=none表示本次未升级
WATCHDOG_ASSESSMENT = Counter(
    "watchdog_assessment_total",
    "Watchdog评估总数(分母盘,含未介入评估)",
    ["level", "verdict"],
)

# ---------------------------------------------------------------------------
# 8quinquies.E3异步工具盘: 挂起/回流唤醒链路观测(async_tool_enabled=true时埋点)
# event: bound(句柄绑定会话) / suspend(会话挂起) / fastpath(挂起前已完成秒回) /
#        wake_injected(回流唤醒注入) / wake_busy(会话忙重试) /
#        wake_dropped(唤醒放弃:会话非WAITING/重试耗尽) / claim_miss(回调无绑定)
# ---------------------------------------------------------------------------
AGENT_ASYNC_TOOL = Counter(
    "agent_async_tool_total",
    "E3异步工具挂起与回流唤醒事件计数",
    ["event"],
)

# ---------------------------------------------------------------------------
# 8sexties.Q3工具审批盘: 审批门禁决策观测(tool_approval_mode=observe/enforce时埋点)
# decision: observed(observe旁路审计) / executed(enforce非门禁工具执行) /
#           intercepted(enforce拦截待批准) / approved_by_user(批准后放行)
# ---------------------------------------------------------------------------
AGENT_TOOL_APPROVAL = Counter(
    "agent_tool_approval_total",
    "Q3工具审批门禁决策计数(按判定分)",
    ["decision"],
)

# ---------------------------------------------------------------------------
# 8septies.S1 Worker盘: Coordinator-Worker派生会话观测(worker_max_concurrency>0时埋点)
# event: spawned(派生) / completed(正常终态) / failed(执行失败) / timeout(超时停止)
# ---------------------------------------------------------------------------
AGENT_WORKER_SESSIONS = Counter(
    "agent_worker_total",
    "S1 Worker派生会话生命周期计数",
    ["event"],
)
