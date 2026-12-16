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

"""任务账本接口响应模型(只读投影, 不含内部路径/密钥)"""
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class TaskWorkerItem(BaseModel):
    """子任务条目: Worker 派生会话的轻量投影(只含可展示字段)"""

    session_id: str = Field(description="子任务会话id")
    title: str = Field(description="子任务标题")
    status: str = Field(description="子任务状态: pending/running/waiting/completed")
    latest_message: str = Field(default="", description="子任务最新消息摘要")
    latest_message_at: Optional[datetime] = Field(default=None, description="子任务最新消息时间(UTC)")


class TaskWorkerView(BaseModel):
    """父任务下的子任务收敛视图

    计数按全部子任务统计, items 只截断展示前若干条;
    state 取最需要用户关注的一档: 有等待 > 有运行/准备 > 全部结束。
    """

    total: int = Field(default=0, description="子任务总数")
    running: int = Field(default=0, description="执行中的子任务数")
    waiting: int = Field(default=0, description="等待你处理的子任务数")
    pending: int = Field(default=0, description="准备中的子任务数")
    completed: int = Field(default=0, description="已结束的子任务数")
    state: str = Field(default="pending", description="收敛状态: waiting/running/completed")
    items: List[TaskWorkerItem] = Field(default_factory=list, description="子任务条目(最多10条)")


class TaskLedgerItem(BaseModel):
    """账本条目: 一个会话即一个任务(进行中或最近完成)"""

    session_id: str = Field(description="会话id")
    title: str = Field(description="任务标题")
    status: str = Field(description="会话状态: pending/running/waiting/completed")
    latest_message: str = Field(default="", description="最新消息摘要")
    latest_message_at: Optional[datetime] = Field(default=None, description="最新消息时间(UTC)")
    updated_at: Optional[datetime] = Field(default=None, description="更新时间(UTC)")
    project_id: Optional[str] = Field(default=None, description="所属项目id")
    project_name: Optional[str] = Field(default=None, description="所属项目名")
    bot_id: Optional[str] = Field(default=None, description="绑定的Bot id")
    automation_task_id: Optional[str] = Field(default=None, description="自动化任务id")
    unread_message_count: int = Field(default=0, description="未读消息数")
    file_count: int = Field(default=0, description="产物数量")
    wait_reason: Optional[str] = Field(
        default=None, description="本轮等待原因(仅等待中且有原因时下发)",
    )
    failure_summary: Optional[str] = Field(
        default=None, description="本轮失败摘要(仅失败轮次下发)",
    )
    origin: Optional[str] = Field(
        default=None,
        description="线索来源: manual/worker/bot/automation/fork(开关关闭时不下发)",
    )
    origin_label: Optional[str] = Field(
        default=None, description="来源文案(手动创建/子任务/Bot 委派/自动化/分叉)",
    )
    origin_from_session_id: Optional[str] = Field(
        default=None, description="可回跳的来源会话id(仅子任务与分叉下发)",
    )
    workers: Optional[TaskWorkerView] = Field(
        default=None, description="子任务收敛视图(开关关闭时为 null 且不下发)",
    )


class TaskArtifactItem(BaseModel):
    """工作产物: 会话内的最终交付文件(不含内部路径与直链)"""

    file_id: str = Field(description="文件id")
    filename: str = Field(description="文件名")
    extension: str = Field(default="", description="扩展名")
    mime_type: str = Field(default="", description="MIME类型")
    size: int = Field(default=0, description="文件大小(字节)")
    sync_status: str = Field(default="SYNCED", description="同步状态")
    session_id: str = Field(description="来源会话id")
    session_title: str = Field(default="", description="来源会话标题")
    session_time: Optional[datetime] = Field(default=None, description="来源会话时间(UTC)")


class TaskLedgerCounts(BaseModel):
    """账本计数

    active = running + waiting + pending（互斥口径），用于"还有几件事没结束"。
    """

    active: int = 0
    running: int = 0
    waiting: int = 0
    pending: int = 0
    recent: int = 0
    artifacts: int = 0
    sessions_scanned: int = 0


class TaskLedgerResponse(BaseModel):
    """任务账本响应"""

    running: List[TaskLedgerItem] = Field(default_factory=list, description="进行中任务")
    recent: List[TaskLedgerItem] = Field(default_factory=list, description="最近完成任务")
    artifacts: List[TaskArtifactItem] = Field(default_factory=list, description="工作产物")
    counts: TaskLedgerCounts = Field(default_factory=TaskLedgerCounts)
