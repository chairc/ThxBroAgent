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

"""项目领域模型: 用户维度的会话分组容器

设计要点:
- 严格遵循项目既有 DDD 分层, 风格对齐 domain/models/automation.py
- 项目归属用户(user_id), 会话通过 sessions.project_id 关联到项目
- 所有持久化时间字段为 naive datetime(对齐落库红线: DB 列为 TIMESTAMP WITHOUT TIME ZONE)
"""
import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class Project(BaseModel):
    """项目领域模型

    项目是"对话(会话)的分组容器": 用户可创建项目并把会话移入其中,
    方便按主题归类管理历史任务。
    """
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))  # 项目id
    user_id: str                                               # 归属用户
    name: str                                                  # 项目名称
    description: str = ""                                      # 项目描述
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)
