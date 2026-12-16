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

"""看门狗片段：评估、纠偏与重规划模板（中英成对）。

用户可见的降级/终止说明由 `app.domain.agents.language.status_text` 提供。
"""

# ============================================================
# Watchdog进展监督(Q1: 规则命中后的语义复核与修正提示模板)
# 被 watchdog_service 引用(fast档轻量调用,非主提示词组装)
# 修改时只需改此处
#
# 设计动机(对齐Super-Agent Watchdog外部监督): 规则层(步骤重复/
# 工具空转/连续失败)命中后,由轻量LLM复核"是正常长任务还是真停滞",
# 防误报;修正提示一次性注入下一步query,不改计划不污染memory。
# 输出契约: 三分类词(中文进展/跑偏/停滞;英文 progressing/drifted/stalled)。
# ============================================================

WATCHDOG_ASSESS_PROMPT_ZH = """你是智能体任务执行监督员。以下是最近的步骤执行轨迹(格式: [状态] 描述 => 结果摘要):
{trajectory}

请判断执行是否仍有实质进展,只回答一个词:
- 进展: 步骤在推进任务目标(即使某步重复但结果在演进/复核属正常)
- 跑偏: 步骤偏离了任务目标(在做无关的事)
- 停滞: 原地打转无实质进展(重复动作且结果不变)

只输出这三个词之一,不要输出其他内容。"""

WATCHDOG_ASSESS_PROMPT_EN = """You are the supervisor of agent task execution. Below is the recent step trajectory (format: [status] description => result summary):
{trajectory}

Decide whether execution is still making substantive progress. Answer with exactly one word:
- progressing: steps are advancing the task goal (a repeated step is fine if results evolve or it is a review)
- drifted: steps have left the task goal (doing unrelated work)
- stalled: going in circles without substantive progress (repeated actions with unchanged results)

Output only one of these three words, nothing else."""

WATCHDOG_CORRECTION_TEMPLATE_ZH = """[执行监督提示] 检测到当前执行可能停滞: {reason}。
请立即改变策略: 不要重复已执行的动作;基于已有结果选择不同路径推进未完成的目标;若当前路径确认不可行,产出基于已有数据的阶段性结果并说明限制。"""

WATCHDOG_CORRECTION_TEMPLATE_EN = """[Execution supervision] Current execution may be stalling: {reason}.
Change strategy immediately: do not repeat actions already performed; choose a different path based on existing results to advance unfinished goals; if the current path is confirmed infeasible, produce interim results from existing data and state the limitations."""

WATCHDOG_REPLAN_TEMPLATE_ZH = """[执行监督提示·强制重排] 连续多次评估仍未取得实质进展: {reason}。
下一步执行前必须重新规划: 放弃当前反复失败/空转的路径,基于已产出的中间结果拆出可落地的新步骤;
已完成的成果不得重复生成;若目标不可达,改为产出基于现有数据的阶段性交付并说明限制。"""

WATCHDOG_REPLAN_TEMPLATE_EN = """[Execution supervision · forced replan] Several consecutive evaluations still show no substantive progress: {reason}.
Before the next step you must replan: abandon the repeatedly failing or idle path and derive actionable new steps from the intermediate results produced so far; do not regenerate completed outputs; if the goal is unreachable, deliver interim results based on existing data and state the limitations."""
