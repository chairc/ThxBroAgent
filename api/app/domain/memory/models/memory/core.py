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

"""记忆领域共享类型与阈值常量。"""
import hashlib
import logging
import re
from app.domain.memory.models.memory_config import DEFAULT_MEMORY_CONFIG as _CFG
from app.domain.ports.sandbox.contract import SANDBOX_WORKDIR
from enum import IntEnum
from pydantic import BaseModel
from typing import Optional
from urllib.parse import urlparse

logger = logging.getLogger("app.domain.memory.models.memory")


class CompressionLevel(IntEnum):
    """压缩级别 - 两层渐进式(Phase E简化: 四层→两层)

    - NONE: 无需压缩
    - NORMAL: 常规压缩 — 统一工具内容截断 + 连续消息合并
    - EMERGENCY: 紧急压缩 — 保留系统提示 + 会话摘要 + 关键事实 + 最近N条
    """
    NONE = 0
    NORMAL = 1
    EMERGENCY = 2

_BROWSER_VIEW_TOOLS = frozenset({"browser_view", "browser_navigate", "browser_restart"})

_BROWSER_ACTION_TOOLS = frozenset({
    "browser_click", "browser_input", "browser_scroll_up", "browser_scroll_down",
    "browser_scroll_to_text", "browser_press_key", "browser_select_option",
    "browser_move_mouse", "browser_wait",
    "browser_wait_for", "browser_network_requests",
})

# browser_console_exec 返回JS执行结果(LLM需读取的data),与click等纯动作工具不同。
# 压缩为"executed"会丢失返回值(会话e3f0762b根因:LLM反复调用console_exec验证
# radio状态,但返回值被压缩为"(browser_console_exec executed)"不可见,浪费调用预算)。
# 单独处理:保留result字段,仅截断过长结果。
_BROWSER_DATA_TOOLS = frozenset({"browser_console_exec"})

_FILE_TOOLS = frozenset({
    "file_write", "file_read", "file_list", "file_delete",
    "write_file", "read_file", "replace_in_file", "find_files",
})

_SHELL_TOOLS = frozenset({"shell_exec", "shell_execute", "shell_read_output", "shell_wait_process", "shell_write_input"})

_SEARCH_TOOLS = frozenset({"search_web"})

_DEEP_RESEARCH_TOOLS = frozenset({"deep_research"})

_MCP_TOOL_PREFIX = "mcp_"  # MCP工具函数名前缀（动态注册，按前缀识别）

# MCP桥接工具(用于按需加载MCP工具,函数名以mcp_tool_开头)
# mcp_tool_search返回的候选工具列表需特殊处理,保留到key_facts防止emergency_compact后重复搜索
_MCP_SEARCH_TOOLS = frozenset({"mcp_tool_search"})

# 步骤完成状态提取正则: 匹配 build_prior_steps_context 注入的"步骤{id}(已完成)：{result}"格式
# 根因: emergency_compact后执行步骤用户消息被压缩,LLM丢失步骤完成状态,
# 重新执行已完成的describe/导出/验证等步骤(会话6d4f313b根因)。
# 提取为step_completed关键事实,压缩后仍可注入系统提示防丢步。
_STEP_COMPLETED_PATTERN = re.compile(r"步骤\s*(\d+)\s*\(已完成\)\s*[:：]\s*([^\n]+)")

# 当前步骤描述提取正则: 从EXECUTION_PROMPT用户消息中提取"当前步骤：{desc}"
_CURRENT_STEP_PATTERN = re.compile(r"当前步骤[：:]\s*(.+?)(?:\n\n|\n⚠️|$)", re.DOTALL)

# 阈值统一由 MemoryConfig 管理，以下常量引用配置，保持向后兼容
_BROWSER_CONTENT_THRESHOLD = _CFG.browser_content_threshold

_SEARCH_RESULT_THRESHOLD = _CFG.search_result_threshold

_SEARCH_RESULT_KEEP = _CFG.search_result_keep

_SHELL_OUTPUT_KEEP = _CFG.shell_output_keep

_FILE_CONTENT_KEEP = _CFG.file_content_keep

_PROTECT_HEAD_COUNT = _CFG.protect_head_count

_PROTECT_TAIL_COUNT = _CFG.protect_tail_count

_MAX_MESSAGES_SOFT = _CFG.max_messages_soft

_MAX_MESSAGES_HARD = _CFG.max_messages_hard

_KEY_FACTS_MAX = _CFG.key_facts_max

_TOOL_RESULT_MAX_LENGTH = _CFG.tool_result_max_length

_BROWSER_RESULT_MAX_LENGTH = _CFG.browser_result_max_length

_FILE_RESULT_MAX_LENGTH = _CFG.file_result_max_length

_SHELL_RESULT_MAX_LENGTH = _CFG.shell_result_max_length

_SEARCH_RESULT_MAX_LENGTH = _CFG.search_result_max_length

_DEEP_RESEARCH_RESULT_MAX_LENGTH = _CFG.deep_research_result_max_length

_SESSION_SUMMARY_MAX = _CFG.session_summary_max

_SESSION_SUMMARY_INJECT_MAX = _CFG.session_summary_inject_max

_COMPRESSION_SUMMARY_PER_OP = _CFG.compression_summary_per_op

# 主动预测压缩阈值
_PROACTIVE_COMPRESS_THRESHOLD = _CFG.proactive_compress_threshold

_REACTIVE_COMPRESS_THRESHOLD = _CFG.reactive_compress_threshold

_CRITICAL_THRESHOLD = _CFG.critical_threshold

_HIGH_PRESSURE_TRUNCATE_MAX = _CFG.high_pressure_truncate_max

# 压缩策略(auto/proactive/reactive),由base.py _should_proactive_compress()使用
_COMPRESSION_STRATEGY = _CFG.compression_strategy

class KeyFact(BaseModel):
    """关键事实条目 - Hermes Agent策展式记忆

    类别覆盖: requirement/url/file/cmd/decision/error/mcp_tool/page_title
    timestamp 为 ISO 格式时间戳，旧记录无此字段时为 None（向后兼容）
    content_hash 基于category+归一化content计算,用于增量去重
    """
    category: str
    content: str
    timestamp: Optional[str] = None
    content_hash: str = ""

    def model_post_init(self, __context) -> None:
        """Pydantic v2后置初始化: 自动计算content_hash(未设置时)

        Args:
            __context: 上下文对象
        """
        if not self.content_hash:
            self.content_hash = self._compute_hash(self.category, self.content)

    @classmethod
    def _compute_hash(cls, category: str, content: str) -> str:
        """基于category+归一化content计算MD5 hash

        归一化策略:
        - url类: 去除查询参数和fragment,仅保留scheme+host+path
        - file类: 去除沙箱前缀/home/ubuntu/
        - 其他: 压缩内部空白
        """
        normalized = content.strip()
        if category == "url":
            try:
                parsed = urlparse(normalized)
                normalized = f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
            except Exception as e:
                # URL解析失败保留原始内容(降级处理,不阻断去重)
                logger.debug(f"URL dedup parsing failed, keeping original content: {e}")
        elif category == "file":
            normalized = normalized.replace(f"{SANDBOX_WORKDIR}/", "")
        else:
            normalized = re.sub(r'\s+', ' ', normalized)
        return hashlib.md5(f"{category}:{normalized}".encode()).hexdigest()

class MemoryMetrics(BaseModel):
    """记忆监控指标(Phase E简化: 移除aggressive_count/minimal_count)"""
    message_count: int = 0
    compact_count: int = 0
    emergency_count: int = 0
    last_compression_level: int = 0  # 最近一次压缩级别（0-2对应CompressionLevel）
    session_summary_chars: int = 0  # 会话进展摘要当前字符数
    last_summary_index: int = 0  # 上次摘要到的消息索引（只摘要新增消息，避免重复堆积）
