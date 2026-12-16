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

"""工业级记忆系统 - 四层渐进式压缩、关键事实提取、容量管控、工具结果截断、图片清理
参考: Hermes Agent 策展式记忆 + 旧项目四层降级恢复机制"""

from app.domain.memory.models.memory.core import (
    CompressionLevel,
    _BROWSER_VIEW_TOOLS,
    _BROWSER_ACTION_TOOLS,
    _BROWSER_DATA_TOOLS,
    _FILE_TOOLS,
    _SHELL_TOOLS,
    _SEARCH_TOOLS,
    _DEEP_RESEARCH_TOOLS,
    _MCP_TOOL_PREFIX,
    _MCP_SEARCH_TOOLS,
    _STEP_COMPLETED_PATTERN,
    _CURRENT_STEP_PATTERN,
    _BROWSER_CONTENT_THRESHOLD,
    _SEARCH_RESULT_THRESHOLD,
    _SEARCH_RESULT_KEEP,
    _SHELL_OUTPUT_KEEP,
    _FILE_CONTENT_KEEP,
    _PROTECT_HEAD_COUNT,
    _PROTECT_TAIL_COUNT,
    _MAX_MESSAGES_SOFT,
    _MAX_MESSAGES_HARD,
    _KEY_FACTS_MAX,
    _TOOL_RESULT_MAX_LENGTH,
    _BROWSER_RESULT_MAX_LENGTH,
    _FILE_RESULT_MAX_LENGTH,
    _SHELL_RESULT_MAX_LENGTH,
    _SEARCH_RESULT_MAX_LENGTH,
    _DEEP_RESEARCH_RESULT_MAX_LENGTH,
    _SESSION_SUMMARY_MAX,
    _SESSION_SUMMARY_INJECT_MAX,
    _COMPRESSION_SUMMARY_PER_OP,
    _PROACTIVE_COMPRESS_THRESHOLD,
    _REACTIVE_COMPRESS_THRESHOLD,
    _CRITICAL_THRESHOLD,
    _HIGH_PRESSURE_TRUNCATE_MAX,
    _COMPRESSION_STRATEGY,
    KeyFact,
    MemoryMetrics,
    logger,
)
from app.domain.memory.models.memory.messages import MemoryMessageMixin
from app.domain.memory.models.memory.pressure import MemoryPressureMixin
from app.domain.memory.models.memory.content import MemoryContentMixin
from app.domain.memory.models.memory.truncation import MemoryTruncationMixin
from app.domain.memory.models.memory.browser_truncation import MemoryBrowserTruncationMixin
from app.domain.memory.models.memory.compression import MemoryCompressionMixin
from app.domain.memory.models.memory.summary import MemorySummaryMixin
from app.domain.memory.models.memory.sanitize import MemorySanitizeMixin
from app.domain.memory.models.memory.model import Memory
