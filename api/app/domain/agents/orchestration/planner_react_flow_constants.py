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

"""Planner→ReAct 流程模块级常量与默认实例。

集中定义上下文注入、话题切换、轮次基线、交付门禁与验证环等共享配置，
供主流程与拆分后的 Mixin 共同引用，原模块保留同名再导出。
"""
from app.domain.app_config.models.app_config import FilePresentationConfig
from app.domain.files.services.presentation import FilePresentationService
from app.domain.memory.models.memory_config import DEFAULT_MEMORY_CONFIG as _CFG

_MAX_INJECT_LENGTH = 1500
_MAX_OSS_KEY_DISPLAY = 120

# 历史摘要段落标记(带结束标记,支持续接会话每轮重建刷新)
_HISTORY_SUMMARY_MARKER = "[历史操作摘要]"
_HISTORY_SUMMARY_END_MARKER = "[/历史操作摘要]"

# 话题切换判定prompt(P3任务边界): 轻量LLM 1-token输出,复用classify_with_llm的降级模式
# 判定为new时重置双Agent任务上下文,防止新任务被上一轮轨迹锚定(会话aad21c64根因)
_TOPIC_SHIFT_PROMPT_ZH = """判断用户新消息与上一任务的关系,仅输出一个词(不要其他内容):
- new: 新消息是一个与上一任务无关的全新任务
- followup: 新消息是上一任务的追问/补充/修改/延续

上一任务: {previous}
用户新消息: {message}

判断(仅输出new或followup):"""

_TOPIC_SHIFT_PROMPT_EN = """Decide the relationship between the user's new message and the previous task. Output exactly one word (nothing else):
- new: the new message is an entirely new task unrelated to the previous task
- followup: the new message is a follow-up/supplement/modification/continuation of the previous task

Previous task: {previous}
User's new message: {message}

Decision (output only new or followup):"""
_TOPIC_SHIFT_TIMEOUT = 5.0  # 判定超时(秒),超时降级为followup(保留历史,不误删追问上下文)

# 会话内对话历史补种上限: 直答通道不写入Agent记忆,续接的完整Agent轮次
# 需从当前会话事件流补齐最近对话,避免模型误判"上下文没有历史对话"
_MAX_HYDRATE_DIALOG_MESSAGES = 20

# 批次45 沙箱交付物主动扫描配置
# 设计原则: 沙箱文件系统是交付物的唯一真相源,不依赖LLM声明(attachments)或文本(result)
# 批次S3.2: 路径与扩展名契约收敛至 sandbox_contract(单一定义点,与 agent_task_runner 共享)
_SANDBOX_SCAN_MAX_FILES = 30  # 扫描结果上限(防爆炸)
# 轮次文件基线(Redis键前缀): 每条新用户消息(新一轮)开始时记录沙箱侧时间戳,
# 汇总阶段只交付该时间点之后产生/更新的文件。沙箱与会话文件跨轮持久, 不按轮
# 过滤会导致"本轮未生成文件却仍显示上一轮交付物"(续接WAITING不刷新, 同轮
# 文件仍可交付)。时间取自沙箱自身(date +%s), 无跨机时钟偏差; Redis不可用时
# 降级为进程内基线, 再不可用则回退全量扫描。
_ROUND_SCOPE_KEY_PREFIX = "round_scope:"
_ROUND_SCOPE_TTL_SECONDS = 24 * 3600  # 覆盖会话超时, 过期即视为无基线

# 批次45 附件门禁配置(done前0附件回退EXECUTING追加生成步骤)
# 仅对强制交付物任务类型生效,避免误伤问答/研究类任务(交付物为文本答案)
_DELIVERABLE_REQUIRED_TASK_TYPES = frozenset({"data_analysis"})  # 强制交付物门禁的任务类型
_DELIVERABLE_RETRY_MAX = 1  # 门禁重试上限(防死循环: LLM再次未生成则放行summarize)

# Q2交付验证环: 判据核验修复上限(防死循环: 超限降级交付并在时间线明示未达项)
_VERIFICATION_RETRY_MAX = 2
# 未达项在修复步骤/降级提示中的展示上限(防长清单刷屏)
_VERIFICATION_FAILURE_DISPLAY_LIMIT = 5

# 阈值统一由 MemoryConfig 管理
# 交付物过滤规则单一数据源为 FilePresentationConfig;
# 此处模块级常量仅为兼容既有测试引用,取值与 FilePresentationConfig 默认值保持一致。
_FILE_PRESENTATION_CONFIG = FilePresentationConfig()
_MAX_DELIVERABLE_FILES = _FILE_PRESENTATION_CONFIG.max_deliverable_files
_NON_RETRYABLE_ERROR_MARKER = _CFG.non_retryable_error_marker

# 模块级默认FilePresentationService实例,供 _get_relevant_files 在测试跳过__init__时兜底
_DEFAULT_FILE_PRESENTATION = FilePresentationService()
