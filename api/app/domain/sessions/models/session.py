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

"""会话领域模型。

定义会话状态、归属、绑定关系，以及文件/Shell 读取响应结构。
"""
import uuid
from datetime import datetime
from enum import Enum
from typing import Optional, List, Dict

from pydantic import BaseModel, Field

from app.domain.sessions.models.event import Event, PlanEvent
from app.domain.files.models.file import File
from app.domain.memory.models.memory import Memory
from app.domain.sessions.models.plan import Plan


class SessionStatus(str, Enum):
    """会话状态类型枚举"""
    PENDING = "pending"  # 等待任务
    RUNNING = "running"  # 运行中
    WAITING = "waiting"  # 等待人类响应
    COMPLETED = "completed"  # 已完成


# 任务账本中仍活跃的主会话，查询和计数必须使用同一口径。
ACTIVE_SESSION_STATUSES = frozenset({
    SessionStatus.PENDING.value, SessionStatus.RUNNING.value, SessionStatus.WAITING.value,
})


class Session(BaseModel):
    """会话领域模型"""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))  # 会话id
    user_id: Optional[str] = None  # 用户id（预留用户关联）
    sandbox_id: Optional[str] = None  # 沙箱id
    task_id: Optional[str] = None  # 运行时Agent任务id(任务实例生命周期管理,非持久化语义)
    automation_task_id: Optional[str] = None  # 自动化任务id(定时/模板任务触发时设置,持久化用于会话列表合并展示)
    automation_task_type: Optional[str] = None  # 自动化任务类型(scheduled/template, 区分会话列表展示图标与标签)
    # S1 Coordinator-Worker: 父会话id(非空=Worker派生会话;不出现在用户会话列表,
    # 不占用户活跃会话配额;事件流/沙箱/预算三重隔离)
    parent_session_id: Optional[str] = None
    # S2 轨迹回放与分叉: 溯源源会话id与分叉锚点事件id(锚点之前的事件前缀
    # 已复制进本会话,锚点及之后被丢弃);分叉会话是普通用户会话(进列表/占配额)
    forked_from_session_id: Optional[str] = None
    fork_anchor_event_id: Optional[str] = None
    project_id: Optional[str] = None  # 项目id(会话归属的项目, 非空表示已被用户移入某项目)
    # U2 Bot 绑定: 会话创建时固定 Bot 与版本, 后续轮次只按 bot_version_id 解析,
    # 不随 Bot 的 active_version 变化漂移; 为空=普通会话(现有行为)
    bot_id: Optional[str] = None
    bot_version_id: Optional[str] = None
    bot_mode: Optional[str] = None  # single/group; 为空=非 Bot 会话
    origin: str = "user"  # user/worker/automation/inbound(会话来源归属)
    title: str = ""  # 标题
    unread_message_count: int = 0  # 未读消息数
    latest_message: str = ""  # 最新消息
    latest_message_at: Optional[datetime] = None  # 最新消息时间
    events: List[Event] = Field(default_factory=list)  # 事件列表
    files: List[File] = Field(default_factory=list)  # 文件列表
    kb_ids: List[str] = Field(default_factory=list)  # 会话挂载的知识库id白名单(空=全部启用库)
    memories: Dict[str, Memory] = Field(default_factory=dict)  # 记忆
    status: SessionStatus = SessionStatus.PENDING  # 状态
    updated_at: datetime = Field(default_factory=datetime.now)  # 更新时间
    created_at: datetime = Field(default_factory=datetime.now)  # 创建时间

    def get_latest_plan(self) -> Optional[Plan]:
        """获取会话中的最新计划"""
        # 1.倒序遍历会话中所有事件消息
        for event in reversed(self.events):
            # 2.判断事件的类型是否为PlanEvent，如果是则提取计划后返回
            if isinstance(event, PlanEvent):
                return event.plan

        return None


class FileReadResponse(BaseModel):
    """沙箱文件读取结果(领域读模型,供应用层返回)"""
    filepath: str
    content: str


class ConsoleRecord(BaseModel):
    """Shell控制台记录模型，包含ps1、command、output"""
    ps1: str
    command: str
    output: str


class ShellReadResponse(BaseModel):
    """沙箱Shell输出读取结果(领域读模型,供应用层返回)"""
    session_id: str
    output: str
    console_records: List[ConsoleRecord] = Field(default_factory=list)
