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

"""ReAct 执行 Agent 共享常量。

集中定义重试上限、summarize 有界等待与心跳、最终语言纠偏、强制轮叙述、
研究/专业能力关键词与内置工具标记，供主模块与各 Mixin 共同引用。
"""

# 失败恢复策略常量
_MAX_RETRY_COUNT = 2  # 最大自动重试次数(不含首次执行)
_NON_RETRYABLE_ERROR_MARKERS = ("迭代超过最大迭代次数",)  # 不可重试的错误标记(会导致无限循环)

# summarize LLM调用有界等待与心跳(会话9843490e实锤):
# 非流式summarize调用挂死时读超时(300s)与任务无事件看门狗(300s)相等,
# 看门狗必先触发并以"任务执行超时"误杀任务,tenacity重试自愈永不及生效。
# 双防线: ①wait_for总上界严格小于看门狗(留前置阶段耗时裕量),超时走
# ErrorEvent→flow层步骤结果兜底交付而非用户可见超时报错;
# ②progress_notifier周期心跳重置看门狗计时器(复用ShellTool进度发布器契约,
# 前置沙箱扫描等阶段耗时较长时同样免于误杀)。
_SUMMARIZE_LLM_TIMEOUT_SECONDS = 240
_SUMMARIZE_HEARTBEAT_SECONDS = 30

# 最终交付语言纠偏: 单次重写超时与指令(缺省关闭,开启后才产生额外LLM调用)
_GUARD_TIMEOUT_SECONDS = 60
_GUARD_REWRITE_INSTRUCTION = {
    "zh": (
        "请把下面的最终回复改写为中文。保持事实、结构、链接、文件名与数字完全不变，"
        "只输出改写后的正文，不要解释：\n\n{text}"
    ),
    "en": (
        "Rewrite the final reply below in English. Keep all facts, structure, links, "
        "file names and numbers unchanged. Output only the rewritten text, no explanation:\n\n{text}"
    ),
}

# 强制轮首个工具调用约定(会话c45ea72c体验回归):
# 强制轮按请求关闭思考(thinking=disabled)以启用tool_choice="required",
# 思考流缺席导致用户视角"无任何输出、工具直接开跑"。
# required仅保证"有工具调用",首个调用对象可被引导指定:
# 约定首个调用为message_notify_user先行简报,恢复可见的过程叙述。
_FORCE_ROUND_NARRATION_ZH = (
    "**首个工具调用约定**：本次执行的第一个工具调用必须是 message_notify_user，"
    "先用一两句话向用户简报当前进度与接下来的动作，随后再继续调用其他工具完成任务。"
)
_FORCE_ROUND_NARRATION_EN = (
    "**First tool call convention**: the first tool call in this execution MUST be "
    "message_notify_user. Briefly tell the user the current progress and what you are "
    "about to do in one or two sentences, then continue calling other tools to finish the task."
)


# 研究类步骤关键词(比 _TOOL_KEYWORD_MAP["deep_research"] 更宽泛,召回优先)
# 新增"研究"/"分析"独立词,覆盖"研究AI趋势"/"分析市场数据"等措辞偏差场景
# 误判代价仅为多装配一个工具(token开销微增),漏判代价是deep_research不可见
_RESEARCH_KEYWORDS: tuple = (
    "深度研究", "deep_research", "调研", "深度搜索", "深度分析",
    "深度调研", "深入研究", "综合研究", "趋势研究", "全面分析",
    "多角度分析", "深度挖掘", "research", "deep search",
    "研究", "分析",  # 扩展: 独立词召回
)

# 专业能力关键词默认值(外置): 当AgentConfig未提供special_capability_keywords时使用
# 与AgentConfig.special_capability_keywords默认值保持一致,保证向后兼容
_DEFAULT_SPECIAL_CAPABILITY_KEYWORDS: tuple = (
    # 多模态能力
    "图片", "图像", "多模态", "ocr", "语音", "视频", "视觉",
    "image", "vision", "speech", "video",
    # 专业领域服务(通用能力类别,非特定供应商,通常由MCP工具提供)
    "天气", "weather", "地图", "map", "位置", "location",
    "翻译", "translate", "汇率", "exchange",
)

# 内置工具与能力标记(步骤已指定时跳过MCP调用引导,避免与内置工具优先原则冲突)
# 与 TOOL_SELECTION_GUIDE_ZH / BUILT_IN_CAPABILITY_ZH 提示词对齐:
#   - 内置研究/搜索工具直接可用,无需额外注入MCP调用引导
#   - 内置编程能力库由沙箱预装,走 shell_execute,非 MCP 专业能力
#   - 已知 MCP 工具名(含 mcp_ 前缀)说明规划阶段已确认工具存在,跳过引导
# 设计动机: AI 趋势研究步骤"使用 deep_research 研究...多模态/视觉方向"中,
# "多模态/视觉"命中专业能力关键词,误注入"必须优先使用MCP工具",
# 与步骤已指定的内置工具 deep_research 冲突,导致 LLM 困惑空转(见 思考.md)。
_BUILT_IN_TOOL_MARKERS: tuple = (
    # 内置研究/搜索工具(步骤已指定时,该能力无需 MCP 调用引导)
    "deep_research", "search_web",
    # 内置编程能力库(沙箱预装,走 shell_execute,非 MCP 专业能力)
    "python-docx", "openpyxl", "python-pptx", "pdfplumber", "reportlab",
    "pandas", "numpy", "matplotlib", "seaborn", "scipy", "scikit-learn",
    "pillow", "beautifulsoup4", "requests",
)
_MCP_TOOL_NAME_PREFIX: str = "mcp_"  # 已知 MCP 工具名前缀,规划阶段已确认,跳过调用引导
