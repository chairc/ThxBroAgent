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

"""自动化片段：Webhook 语义过滤与例行流程提取。"""

# ============================================================
# Q4-C二级语义过滤判定提示词(webhook事件是否需要任务行动)
# 被 webhook_semantic_filter 引用(fast档轻量调用,纯文本判定)
# 修改时只需改此处
#
# 设计动机: 心跳/巡检完成/无变化类事件频繁触发同一任务纯属噪音,
# 每次都新建会话浪费执行管道;fast档单次判定拦截"无需行动"事件。
# 输出契约: 仅两个词之一——行动 / 忽略(关键词判定见过滤器常量)。
# ============================================================

WEBHOOK_SEMANTIC_FILTER_PROMPT_ZH = """你是自动化任务的事件过滤判定器。

定时任务名称: {task_name}
任务指令: {task_message}

外部系统刚推送了一条触发事件,事件数据如下:
{payload}

请判断: 该事件内容是否真的需要执行上述任务(如产生了新数据/异常告警/用户动作等待处理),还是属于无需行动的噪音(如心跳保活/周期巡检正常完成/状态无变化/重复通知)?

只回答一个词: 行动(需要执行任务) 或 忽略(无需执行,属噪音事件)。不要输出其他内容。"""

WEBHOOK_SEMANTIC_FILTER_PROMPT_EN = """You are the event filter for automation tasks.

Scheduled task name: {task_name}
Task instruction: {task_message}

An external system just pushed a trigger event with the following data:
{payload}

Decide whether this event really requires running the task above (for example new data, an anomaly alert, or a user action waiting to be handled), or whether it is noise that needs no action (for example heartbeat keep-alive, a periodic check that finished normally, no state change, or a duplicate notification).

Answer with exactly one word: act (the task should run) or ignore (no action needed, noise event). Output nothing else."""


# ============================================================
# Q5例程蒸馏提示词(会话轨迹→可调度任务模板)
# 被 routine_extraction_service 引用(fast档轻量调用,JSON输出)
# 修改时只需改此处
#
# 设计动机(对齐Grok Bot Routine"录一次→复用"): 成功会话的轨迹
# 泛化为参数化模板——日期/区间/对象名等易变值抽为{{槽位}}, 固定
# 流程沉淀进template, 供定时/webhook触发复用, 边际成本趋零。
# 输出契约: 严格JSON(template/slots/steps_digest/description)。
# ============================================================

ROUTINE_EXTRACTION_PROMPT_ZH = """你是例程蒸馏助手。以下是一次成功完成的智能体会话轨迹, 请将其泛化为可被定时/事件触发复用的"任务模板"。

会话轨迹:
{trajectory}

蒸馏要求:
- template: 参数化任务指令。把每次执行会变化的值(日期/时间范围/数据对象名/数量阈值等)替换为占位符, 占位符必须使用双花括号格式(错误示例: {行数} ✗ 单花括号 / 正确示例: {{行数}} 或 {{row_count}} ✓ 双花括号), 固定不变的流程与要求完整保留(含输出格式与交付要求); 日期类需求优先使用内置变量{{date}}/{{weekday}}占位
- slots: 占位符定义数组(name须与template中占位符一致且为小写英文与下划线; description说明取值语义; 若轨迹中有明显的惯用取值可给default_value)
- steps_digest: 用1-5行概括源会话的关键步骤序列(中文, 供人工审阅)
- description: 一句话说明该例程用途(≤60字符)

仅输出JSON(无其他文字):
{{"template": "...", "slots": [{{"name": "...", "description": "...", "default_value": ""}}], "steps_digest": "...", "description": "..."}}"""

ROUTINE_EXTRACTION_PROMPT_EN = """You are a routine distillation assistant. The following is the trajectory of a successfully completed agent session; generalize it into a reusable "task template" that can be triggered by schedules or events.

Session trajectory:
{trajectory}

Distillation requirements:
- template: a parameterized task instruction. Replace values that change between runs (dates, time ranges, data object names, count thresholds, and so on) with placeholders. Placeholders must use double braces (wrong: {row_count} with single braces; correct: {{row_count}} with double braces). Keep the stable workflow and requirements intact (including output format and delivery requirements). For date-related needs, prefer the built-in placeholders {{date}} / {{weekday}}.
- slots: array of placeholder definitions (name must match the placeholder in template and use lowercase English with underscores; description explains the value semantics; provide default_value when the trajectory has an obvious customary value)
- steps_digest: summarize the key step sequence of the source session in 1-5 lines (in English, for human review)
- description: one sentence describing the purpose of this routine (at most 60 characters)

Output JSON only (no other text):
{{"template": "...", "slots": [{{"name": "...", "description": "...", "default_value": ""}}], "steps_digest": "...", "description": "..."}}"""

