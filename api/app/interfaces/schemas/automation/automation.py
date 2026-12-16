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

"""自动化任务请求/响应Schema: 定时任务 / 模板任务 / 任务执行记录

风格对齐 interfaces/schemas/session.py, 全部使用Pydantic BaseModel。
"""
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field

from app.domain.automation.models.automation import (
    ScheduleType,
    TaskType,
    TaskExecutionEnv,
    TriggerType,
    ExecutionStatus,
)


# ==================== 定时任务 Schema ====================

class ScheduledTaskCreateRequest(BaseModel):
    """创建定时任务请求"""
    name: str = Field(..., max_length=50, description="任务名称")
    message: str = Field(..., description="任务指令")
    attachments: List[str] = Field(default_factory=list, description="附件文件id列表")
    schedule_type: ScheduleType = Field(default=ScheduleType.ONCE, description="调度策略")
    time_of_day: str = Field(default="09:00", description="HH:MM(daily/weekly/monthly)")
    weekdays: List[int] = Field(default_factory=list, description="weekly: 0=周一…6=周日")
    day_of_month: Optional[int] = Field(default=None, ge=1, le=31, description="monthly: 1-31")
    run_at: Optional[datetime] = Field(default=None, description="once: 一次性执行时间")
    cron_expression: Optional[str] = Field(default=None, max_length=100, description="cron: 五段表达式")
    timezone: str = Field(default="Asia/Shanghai", description="任务级时区")
    execution_env: TaskExecutionEnv = Field(
        default=TaskExecutionEnv.AUTO,
        description="执行环境: auto=云端沙箱(节点在线自动附加本机工具) / local_node=用户本机(离线时任务失败)",
    )
    enabled: bool = Field(default=True, description="启用开关")
    webhook_direct_session_id: Optional[str] = Field(
        default=None, max_length=64,
        description="事件直通会话ID(webhook/mcp_event: 触发事件注入该既有会话而非新建)",
    )
    quiet_hours_start: Optional[str] = Field(
        default=None, max_length=5, description="静默时段开始HH:MM(空=不启用)",
    )
    quiet_hours_end: Optional[str] = Field(
        default=None, max_length=5, description="静默时段结束HH:MM(支持跨零点,空=不启用)",
    )
    webhook_allowed_cidrs: List[str] = Field(
        default_factory=list, description="webhook来源IP白名单(CIDR,空=不限制)",
    )
    mcp_server_name: Optional[str] = Field(
        default=None, max_length=255, description="mcp_event: 订阅的MCP服务名(需与MCP配置名一致)",
    )
    mcp_event_methods: List[str] = Field(
        default_factory=list, description="mcp_event: 通知方法白名单(空=该服务全部通知)",
    )
    mcp_event_keyword: Optional[str] = Field(
        default=None, max_length=255, description="mcp_event: 载荷关键词过滤(空=不限制)",
    )
    routine_id: Optional[str] = Field(
        default=None, max_length=64,
        description="绑定例程ID(触发时以例程模板渲染替代静态指令,空=普通任务)",
    )


class ScheduledTaskUpdateRequest(BaseModel):
    """更新定时任务请求(全字段可选)"""
    name: Optional[str] = Field(default=None, max_length=50)
    message: Optional[str] = None
    attachments: Optional[List[str]] = None
    schedule_type: Optional[ScheduleType] = None
    time_of_day: Optional[str] = None
    weekdays: Optional[List[int]] = None
    day_of_month: Optional[int] = Field(default=None, ge=1, le=31)
    run_at: Optional[datetime] = None
    cron_expression: Optional[str] = Field(default=None, max_length=100)
    timezone: Optional[str] = None
    execution_env: Optional[TaskExecutionEnv] = None
    enabled: Optional[bool] = None
    webhook_direct_session_id: Optional[str] = Field(default=None, max_length=64)
    quiet_hours_start: Optional[str] = Field(default=None, max_length=5)
    quiet_hours_end: Optional[str] = Field(default=None, max_length=5)
    webhook_allowed_cidrs: Optional[List[str]] = None
    mcp_server_name: Optional[str] = Field(default=None, max_length=255)
    mcp_event_methods: Optional[List[str]] = None
    mcp_event_keyword: Optional[str] = Field(default=None, max_length=255)
    routine_id: Optional[str] = Field(default=None, max_length=64)


class ScheduledTaskItem(BaseModel):
    """定时任务列表条目"""
    task_id: str
    name: str
    message: str
    attachments: List[str] = Field(default_factory=list)
    schedule_type: ScheduleType
    time_of_day: str = "09:00"
    weekdays: List[int] = Field(default_factory=list)
    day_of_month: Optional[int] = None
    run_at: Optional[datetime] = None
    cron_expression: Optional[str] = None
    timezone: str = "Asia/Shanghai"
    execution_env: TaskExecutionEnv = TaskExecutionEnv.AUTO
    enabled: bool = True
    # Q4事件触发: 仅webhook类型返回(密钥属主可见,用于调用方配置HMAC签名)
    webhook_secret: Optional[str] = None
    webhook_url: Optional[str] = None
    # Q4-B3事件直通: 直通会话ID(空=每次触发新建会话)
    webhook_direct_session_id: Optional[str] = None
    # Q4事件过滤与MCP事件订阅配置
    quiet_hours_start: Optional[str] = None
    quiet_hours_end: Optional[str] = None
    webhook_allowed_cidrs: List[str] = Field(default_factory=list)
    mcp_server_name: Optional[str] = None
    mcp_event_methods: List[str] = Field(default_factory=list)
    mcp_event_keyword: Optional[str] = None
    # Q5例程绑定: 绑定例程ID(空=普通静态指令任务)
    routine_id: Optional[str] = None
    next_run_at: Optional[datetime] = None
    last_run_at: Optional[datetime] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class ListScheduledTaskResponse(BaseModel):
    """定时任务列表响应"""
    tasks: List[ScheduledTaskItem]


class CreateTaskResponse(BaseModel):
    """创建任务响应(返回任务id)"""
    task_id: str


class TriggerTaskResponse(BaseModel):
    """触发任务执行响应(返回执行id+会话id, 前端据此跳转)"""
    execution_id: str
    session_id: Optional[str] = None
    status: str = "running"


# ==================== 模板任务 Schema ====================

class TemplateTaskCreateRequest(BaseModel):
    """创建模板任务请求"""
    name: str = Field(..., max_length=50, description="模板名称")
    description: str = Field(default="", description="模板描述")
    message: str = Field(..., description="预置指令")
    attachments: List[str] = Field(default_factory=list, description="预置附件文件id列表")


class TemplateTaskUpdateRequest(BaseModel):
    """更新模板任务请求(全字段可选)"""
    name: Optional[str] = Field(default=None, max_length=50)
    description: Optional[str] = None
    message: Optional[str] = None
    attachments: Optional[List[str]] = None


class TemplateTaskTriggerRequest(BaseModel):
    """触发模板任务请求(支持message/attachments覆盖)"""
    message_override: Optional[str] = Field(default=None, description="覆盖模板message")
    attachments_override: Optional[List[str]] = Field(default=None, description="覆盖模板附件")


class TemplateTaskItem(BaseModel):
    """模板任务列表条目"""
    task_id: str
    name: str
    description: str = ""
    message: str
    attachments: List[str] = Field(default_factory=list)
    last_triggered_at: Optional[datetime] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class ListTemplateTaskResponse(BaseModel):
    """模板任务列表响应"""
    tasks: List[TemplateTaskItem]


# ==================== 任务执行记录 Schema ====================

class TaskExecutionItem(BaseModel):
    """任务执行记录条目"""
    execution_id: str
    task_id: str
    task_type: TaskType
    task_name: str = ""
    session_id: Optional[str] = None
    trigger_type: TriggerType
    status: ExecutionStatus
    message_snapshot: str = ""
    attachments_snapshot: List[str] = Field(default_factory=list)
    error: Optional[str] = None
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    created_at: Optional[datetime] = None


class ExecutionPaginationMeta(BaseModel):
    """执行历史分页元数据"""
    page: int
    page_size: int
    total: int
    total_pages: int


class ListTaskExecutionResponse(BaseModel):
    """执行历史列表响应"""
    executions: List[TaskExecutionItem]
    pagination: Optional[ExecutionPaginationMeta] = None
