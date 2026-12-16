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

"""技能使用记录领域模型(C4效果回流)

设计要点:
- 记录skill工具的每次match/get_guide调用(会话内), 管理端按技能聚合
  使用次数/工具成功率/会话完成率, 为技能治理(淘汰/优化)提供数据
- OC2判据落地: session_done=会话终局done(非error)时终局回填;
  统计口径"会话成功完成率"=avg(session_done)
- 写入为fire-and-forget(技能记录绝不阻断会话主链路)
"""
import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class SkillUsage(BaseModel):
    """技能使用记录(一次skill工具调用一行)"""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    skill_name: str                                           # 技能名(系统/用户同名合并统计)
    skill_id: str = ""                                        # 稳定技能ID(统一技能中心)
    version_id: str = ""                                      # 技能版本ID(调用时版本快照)
    session_id: str                                           # 归属会话(终局回填关联)
    user_id: str = ""                                         # 归属用户(治理视角)
    matched_query: str = ""                                   # 触发查询(query参数快照)
    tool_success: bool = True                                 # 本次工具调用是否成功
    session_done: bool = False                                # 会话终局是否done(回填)
    created_at: datetime = Field(default_factory=datetime.now)
