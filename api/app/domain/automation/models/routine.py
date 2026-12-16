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

"""Q5例程领域模型: 成功会话轨迹固化为可调度例程(轨迹→例程→复用)

设计要点(对齐Grok Bot Routine"录一次→复用", 演进方案Q5):
- template: 任务模板指令, 含 {{slot}} 占位符——触发时由事件payload/内置时间变量填充,
  敏感与易变参数槽位化, 避免硬编码漂移
- slots: 槽位定义(name/description/default_value), 触发时缺失槽保留占位并附注,
  例程模式允许ask_user补齐(区别于即时任务"交付红线禁提问")
- steps_digest: 源会话关键步骤序列摘要(蒸馏产物, 供人工审阅与执行参考)
- version: 模板/槽位变更递增(热更观测, 对齐技能stat指纹思想)
- 触发绑定复用既有ScheduledTask(routine_id列), 不新建绑定实体——Q4触发器
  (cron/webhook/手动)即例程的调度面
"""
import uuid
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class RoutineSlot(BaseModel):
    """例程参数槽位定义"""

    name: str = Field(..., max_length=50, description="槽位名(与模板{{占位符}}同名)")
    description: str = Field(default="", max_length=200, description="槽位语义(触发时填充依据)")
    default_value: str = Field(default="", max_length=200, description="缺省值(可选,触发未提供时使用)")


class Routine(BaseModel):
    """例程(可调度任务模板)"""

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str                                                    # 归属用户
    name: str = Field(..., max_length=50, description="例程名称")
    description: str = Field(default="", max_length=200, description="一句话用途说明")
    template: str = Field(..., description="任务模板指令,含{{slot}}占位符")
    slots: List[RoutineSlot] = Field(default_factory=list)          # 参数槽位定义
    steps_digest: str = Field(default="", description="源会话关键步骤摘要(蒸馏产物)")
    source_session_id: Optional[str] = None                         # 来源会话(蒸馏溯源)
    enabled: bool = True                                            # 启停(停用后任务触发降级原文)
    version: int = 1                                                # 变更递增(热更观测)
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)
