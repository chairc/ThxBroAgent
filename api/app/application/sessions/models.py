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

"""会话域应用层模型（被 interfaces/schemas/sessions/session.py 重导出）"""
from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field
from app.domain.sessions.models.session import SessionStatus

class ListSessionItem(BaseModel):
    """会话列表条目基础信息"""
    session_id: str = ""
    title: str = ""
    automation_task_id: Optional[str] = None  # 自动化任务id(非空表示该会话由定时/模板任务触发,用于列表合并展示)
    automation_task_type: Optional[str] = None  # 自动化任务类型(scheduled/template, 区分列表展示图标与标签)
    project_id: Optional[str] = None  # 项目id(非空表示该会话已被用户移入某项目, 前端据此分组展示)
    kb_ids: List[str] = Field(default_factory=list)  # 会话挂载的知识库id白名单(空=全部启用库)
    # U2 Bot 绑定: 非空表示该会话为 Bot 1v1/群聊会话
    bot_id: Optional[str] = None
    bot_mode: Optional[str] = None
    origin: str = "user"
    latest_message: str = ""
    latest_message_at: Optional[datetime] = Field(default_factory=datetime.now)
    status: SessionStatus = SessionStatus.PENDING
    unread_message_count: int = 0
