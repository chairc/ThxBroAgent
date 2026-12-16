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

"""自动化任务领域模型: 定时任务 / 模板任务 / 任务执行记录 + 调度/触发/状态枚举

设计要点:
- 严格遵循项目既有 DDD 分层, 风格对齐 domain/models/session.py
- 所有持久化时间字段为 naive datetime(对齐 §2.6-1 红线: DB 列为 TIMESTAMP WITHOUT TIME ZONE)
- 调度器内部计算用 aware(pytz), 落库前统一 .replace(tzinfo=None)
"""
import uuid
from datetime import datetime
from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, Field


class ScheduleType(str, Enum):
    """调度策略类型枚举"""
    ONCE = "once"          # 一次性执行
    DAILY = "daily"        # 每日
    WEEKLY = "weekly"      # 每周(多选星期)
    MONTHLY = "monthly"    # 每月(指定日)
    CRON = "cron"          # 自定义 cron 表达式
    WEBHOOK = "webhook"    # Q4事件触发: 外部系统经HMAC签名webhook触发(无时间排程)
    MCP_EVENT = "mcp_event"  # Q4事件触发: 订阅MCP服务端推送通知触发(无时间排程)


class TriggerType(str, Enum):
    """任务触发方式枚举"""
    SCHEDULE = "schedule"  # 调度器自动触发
    MANUAL = "manual"      # 用户手动触发
    WEBHOOK = "webhook"    # Q4: 外部事件触发(HMAC签名验证通过)
    MCP_EVENT = "mcp_event"  # Q4: MCP服务端推送事件触发


class ExecutionStatus(str, Enum):
    """任务执行状态枚举

    注意: SKIPPED仅作内存哨兵值(重叠保护/任务不存在时返回给调用方判断),
    不落库持久化。等待表示本次执行已交还会话，无需继续持有租约。
    """
    RUNNING = "running"    # 执行中
    WAITING = "waiting"    # 等待输入或异步结果
    SUCCESS = "success"    # 成功
    FAILED = "failed"      # 失败
    SKIPPED = "skipped"    # 跳过(内存哨兵, 不落库: 重叠保护/任务不存在)


class TaskType(str, Enum):
    """任务类型枚举(执行记录关联用)"""
    SCHEDULED = "scheduled"  # 定时任务
    TEMPLATE = "template"    # 模板任务


class TaskExecutionEnv(str, Enum):
    """定时任务执行环境枚举(S4, 对齐Manus Scheduled Tasks×My Computer)

    会话创建本身不做环境选择(Manus实证: 新会话默认云沙箱, 本地能力由
    "节点在线自动装配"接入); 该字段仅用于定时任务显式声明本机作业语义。
    """
    AUTO = "auto"              # 云端沙箱执行; 用户节点在线时自动附加本地工具(默认)
    LOCAL_NODE = "local_node"  # 用户本机执行: 触发时校验节点在线, 离线直接失败


class ScheduledTask(BaseModel):
    """定时任务领域模型

    next_run_at / last_run_at / run_at 均为 naive datetime(落库红线),
    调度器在 add_job 后读取 job.next_run_time 并去 tzinfo 后赋值 next_run_at。
    """
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str                                           # 归属用户
    name: str                                              # 任务名称
    message: str                                           # 任务指令
    attachments: List[str] = Field(default_factory=list)   # 附件文件 id 列表
    schedule_type: ScheduleType = ScheduleType.ONCE        # 调度策略
    time_of_day: str = "09:00"                             # HH:MM(daily/weekly/monthly)
    weekdays: List[int] = Field(default_factory=list)      # weekly: 0=周一 … 6=周日
    day_of_month: Optional[int] = None                     # monthly: 1-31
    run_at: Optional[datetime] = None                      # once: 一次性执行时间(naive)
    cron_expression: Optional[str] = None                  # cron: 五段表达式
    timezone: str = "Asia/Shanghai"                        # 任务级时区
    execution_env: TaskExecutionEnv = TaskExecutionEnv.AUTO  # 执行环境(S4: auto云端/local_node本机)
    enabled: bool = True                                   # 启用开关
    # Q4事件触发: webhook签名密钥(仅webhook类型,创建时服务端生成;鉴权=HMAC-SHA256(raw_body))
    webhook_secret: Optional[str] = None
    # Q4-B3事件直通: webhook触发注入的既有会话ID(仅webhook类型;配置后事件消息
    # 注入该会话续接而非新建会话,会话须归属同任务属主;空=每次触发新建会话)
    webhook_direct_session_id: Optional[str] = None
    # Q4事件过滤: 静默时段(HH:MM,任务时区内事件不触发;空=全天可触发)与来源IP白名单(CIDR,空=不限制)
    quiet_hours_start: Optional[str] = None
    quiet_hours_end: Optional[str] = None
    webhook_allowed_cidrs: List[str] = Field(default_factory=list)
    # Q4 MCP事件触发(仅mcp_event类型): 订阅的MCP服务名 + 通知方法白名单(空=全部) + 载荷关键词(空=全部)
    mcp_server_name: Optional[str] = None
    mcp_event_methods: List[str] = Field(default_factory=list)
    mcp_event_keyword: Optional[str] = None
    # Q5例程绑定: 触发时以例程模板渲染(event payload/时间变量填槽)替代静态message;
    # 空=普通静态指令任务。例程停用/缺失时降级用message原文(不阻断触发)
    routine_id: Optional[str] = None
    next_run_at: Optional[datetime] = None                 # 下次执行时间(naive, 列表展示)
    last_run_at: Optional[datetime] = None                 # 最近触发时间
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)


class TemplateTask(BaseModel):
    """模板任务领域模型: 可复用指令+附件, 用户触发时可临时覆盖"""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str                                           # 归属用户
    name: str                                              # 模板名称
    description: str = ""                                  # 模板描述
    message: str                                           # 预置指令
    attachments: List[str] = Field(default_factory=list)   # 预置附件文件 id 列表
    last_triggered_at: Optional[datetime] = None           # 最近触发时间
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)


class TaskExecution(BaseModel):
    """任务执行记录领域模型

    started_at / finished_at 为 naive datetime(落库红线)。
    message_snapshot / attachments_snapshot 记录本次实际执行内容(含 override),
    任务删除后历史仍可读。
    """
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    task_id: str                                           # 关联任务 id
    task_type: TaskType                                    # scheduled / template
    task_name: str = ""                                    # 任务名快照(任务删除后历史可读)
    user_id: str                                           # 归属用户
    session_id: Optional[str] = None                       # 关联会话 id(前端跳转用)
    trigger_type: TriggerType = TriggerType.MANUAL         # 触发方式
    status: ExecutionStatus = ExecutionStatus.RUNNING      # 执行状态
    message_snapshot: str = ""                             # 实际执行的 message
    attachments_snapshot: List[str] = Field(default_factory=list)  # 实际执行的附件 id 列表
    error: Optional[str] = None                            # 失败/跳过原因
    # 执行归属与租约: 仅running记录有效, 用于区分"进程崩溃孤儿"与"其他副本活跃任务"
    worker_id: Optional[str] = None                        # 执行该记录的进程实例标识
    lease_expires_at: Optional[datetime] = None            # 租约到期时间(naive, 心跳续期)
    started_at: Optional[datetime] = None                  # 开始时间(naive)
    finished_at: Optional[datetime] = None                 # 结束时间(naive)
    created_at: datetime = Field(default_factory=datetime.now)
