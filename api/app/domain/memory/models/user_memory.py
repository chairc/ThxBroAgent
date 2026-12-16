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

"""用户长期记忆领域模型(L2, 双形态升级方案轨道三M1)

设计要点(对齐 knowledge.py):
- 记忆为"规范化短句"(由Agent显式沉淀, 语义收敛), 检索走项目既有
  PG FTS链路(应用层CJK预分词, 复用knowledge cjk_tokenizer)——
  不引入pgvector/embedding外部依赖(方案R3既定备选路径)
- category双区对齐方案"画像块与事实块": preference(偏好)/fact(事实)/project(项目背景)
- 一切读写以user_id属主过滤为红线(跨用户不可见)
- 持久化时间字段为naive datetime(对齐落库红线: TIMESTAMP WITHOUT TIME ZONE)
"""
import uuid
from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


class MemoryCategory(str, Enum):
    """记忆类别(规划"画像/事实"双区的最小集)"""
    PREFERENCE = "preference"  # 用户偏好(表达/流程/工具习惯)
    FACT = "fact"              # 稳定事实(身份/环境/约束)
    PROJECT = "project"        # 项目背景(长期项目的关键上下文)


class MemoryScope(str, Enum):
    """记忆分域(Q3 Bot治理)

    - shared: 用户域共享记忆,该用户的所有Bot/会话可见(默认,兼容既有行为)
    - isolated: Bot角色域记忆,按(bot_id, user_id)分片,其他Bot不可见;
      冷启动时检索回退shared兜底(方案Q3"分片记忆冷启动→全局兜底")
    - project: 项目域记忆,按(project_id, user_id)分片,仅该项目下的会话可见;
      分片为空时同样回退shared兜底(P1-1 项目级记忆)
    优先级: isolated > project > shared。
    与sessions.memories的边界: 后者是LLM短期工作上下文(按agent_name组织的
    对话记忆,随会话生命周期管理),本模型是显式沉淀的规范化长期事实,两者
    不做双写,仅读取路径互补。
    """
    SHARED = "shared"
    ISOLATED = "isolated"
    PROJECT = "project"


class UserMemory(BaseModel):
    """用户长期记忆条目: 跨会话沉淀的规范化知识单元"""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))  # 记忆id
    user_id: str                                                # 归属用户(隔离红线)
    content: str                                                # 记忆正文(规范化短句)
    category: str = MemoryCategory.FACT.value                   # 类别: preference/fact/project
    source_session_id: str = ""                                 # 来源会话(审计回溯)
    status: str = "active"                                      # 状态: active/archived(软删)
    memory_scope: str = MemoryScope.SHARED.value                # 分域: shared/isolated/project
    bot_id: str = ""                                            # Bot分域键(非isolated时为空)
    project_id: str = ""                                        # 项目分域键(非project时为空)
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)
