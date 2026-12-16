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

"""工业级记忆模型：字段声明与按职责组合的方法 mixin。"""
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, PrivateAttr

from app.domain.memory.models.memory.core import KeyFact, MemoryMetrics
from app.domain.memory.models.memory.messages import MemoryMessageMixin
from app.domain.memory.models.memory.pressure import MemoryPressureMixin
from app.domain.memory.models.memory.content import MemoryContentMixin
from app.domain.memory.models.memory.truncation import MemoryTruncationMixin
from app.domain.memory.models.memory.browser_truncation import MemoryBrowserTruncationMixin
from app.domain.memory.models.memory.compression import MemoryCompressionMixin
from app.domain.memory.models.memory.summary import MemorySummaryMixin
from app.domain.memory.models.memory.sanitize import MemorySanitizeMixin


class Memory(
    MemoryMessageMixin,
    MemoryPressureMixin,
    MemoryContentMixin,
    MemoryTruncationMixin,
    MemoryBrowserTruncationMixin,
    MemoryCompressionMixin,
    MemorySummaryMixin,
    MemorySanitizeMixin,
    BaseModel,
):
    """工业级记忆系统

    架构设计（参考Hermes Agent）：
    - L1 短期上下文：messages消息列表，滑动窗口管理
    - L2 关键事实：key_facts策展式记忆，压缩后保留
    - L3 用户关联：通过Session.user_id预留
    - L4 持久归档：通过PostgreSQL JSONB持久化

    两层渐进式压缩(Phase E简化: 四层→两层):
    - compact(): 常规压缩 — 统一工具内容截断 + 连续消息合并
    - emergency_compact(): 紧急压缩 — 保留系统提示+会话摘要+关键事实+最近N条
    """
    messages: List[Dict[str, Any]] = Field(default_factory=list)
    key_facts: List[KeyFact] = Field(default_factory=list)
    session_summary: str = ""  # 跨压缩周期累积的会话进展摘要（永不压缩，压缩前追加）
    # U5 任务工作笔记: 复用 sessions.memories JSONB，不建表; None=未启用/未写入
    task_state: Optional[Dict[str, Any]] = None
    metrics: MemoryMetrics = Field(default_factory=MemoryMetrics)
    # Batch 33: 脏标记(PrivateAttr不参与序列化),变更方法置脏,LLM调用边界统一刷盘
    _dirty: bool = PrivateAttr(default=False)
