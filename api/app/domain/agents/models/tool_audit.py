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

"""Q3工具治理: 工具调用审计留痕领域模型

只审计产生副作用能力的调用(effect=read不落库):
- observe模式: write/dangerous执行 → decision=observed
- enforce模式: write执行 → decision=executed; dangerous首次 → intercepted;
  用户批准后重试放行 → approved_by_user
最新一条审计记录即该(会话,工具,参数指纹)的当前状态,enforce重试放行
判定以本表为跨副本共享事实源(多副本部署下内存态不可靠)。
"""
import uuid
from datetime import datetime

from pydantic import BaseModel, Field


# 审计判定值(有界集合,对应审计表decision列)
DECISION_INTERCEPTED = "intercepted"          # enforce拦截(待用户批准)
DECISION_APPROVED_BY_USER = "approved_by_user"  # 用户批准后放行执行
DECISION_OBSERVED = "observed"                # observe模式旁路审计
DECISION_EXECUTED = "executed"                # enforce模式非门禁工具直接执行
DECISION_DEGRADED = "degraded"                # 审批服务不可用(fail-closed拦截,不落库)
DECISION_DENIED = "denied"                    # U7 Bot 策略拒绝执行(不进入审批)


class ToolAuditLog(BaseModel):
    """工具调用审计记录"""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    session_id: str  # 会话id
    user_id: str  # 归属用户id
    tool_name: str  # LLM调用的函数名
    effect: str  # 效果等级(read/write/dangerous)
    decision: str  # 判定(intercepted/approved_by_user/observed/executed)
    args_digest: str  # 参数指纹(工具名+参数规范化摘要hash,放行判定键)
    args_summary: str = ""  # 参数摘要(截断JSON,供人工审计,默认空)
    created_at: datetime = Field(default_factory=datetime.now)
