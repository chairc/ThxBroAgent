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

"""自动化任务ORM模型: 定时任务 / 模板任务 / 任务执行记录

风格对齐 infrastructure/models/session.py, 严格遵循 §2.6 工程约束:
- 所有 DateTime 列为 TIMESTAMP WITHOUT TIME ZONE(naive), 调度器落库前去 tzinfo
- from_domain/update_from_domain 不可排除 started_at/finished_at 等时间字段
- JSONB 写入前由仓储层经 sanitize_for_postgres 消毒(防 \u0000)
"""
import uuid
from datetime import datetime
from typing import List, Optional

from sqlalchemy import (
    String,
    Integer,
    Boolean,
    DateTime,
    Text,
    text,
    Index,
    PrimaryKeyConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.persistence.base import Base
from app.domain.automation.models.automation import (
    ScheduledTask,
    TemplateTask,
    TaskExecution,
)
from app.domain.automation.models.routine import Routine, RoutineSlot


class ScheduledTaskModel(Base):
    """定时任务ORM模型"""
    __tablename__ = "scheduled_tasks"
    __table_args__ = (
        PrimaryKeyConstraint("id", name="pk_scheduled_tasks_id"),
    )

    id: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    user_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    attachments: Mapped[List[str]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'[]'::jsonb"),
    )
    schedule_type: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'once'"),
    )
    time_of_day: Mapped[str] = mapped_column(
        String(5),
        nullable=False,
        server_default=text("'09:00'"),
    )
    weekdays: Mapped[List[int]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'[]'::jsonb"),
    )
    day_of_month: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    run_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    cron_expression: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    timezone: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        server_default=text("'Asia/Shanghai'"),
    )
    execution_env: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        server_default=text("'auto'"),
    )
    enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("true"),
    )
    # Q4事件触发: webhook签名密钥(仅webhook类型任务使用,其余类型为NULL)
    webhook_secret: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    # Q4-B3事件直通: webhook触发注入的既有会话ID(仅webhook类型,空=每次新建会话)
    webhook_direct_session_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    # Q4事件过滤: 静默时段 + 来源IP白名单; Q4 MCP事件: 订阅服务/方法白名单/关键词
    quiet_hours_start: Mapped[Optional[str]] = mapped_column(String(5), nullable=True)
    quiet_hours_end: Mapped[Optional[str]] = mapped_column(String(5), nullable=True)
    webhook_allowed_cidrs: Mapped[List[str]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb"),
    )
    mcp_server_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)
    mcp_event_methods: Mapped[List[str]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb"),
    )
    mcp_event_keyword: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    # Q5例程绑定: 触发时以例程模板渲染替代静态message(空=普通任务)
    routine_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    next_run_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    last_run_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP(0)"),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        onupdate=datetime.now,
        server_default=text("CURRENT_TIMESTAMP(0)"),
    )

    @classmethod
    def from_domain(cls, task: ScheduledTask) -> "ScheduledTaskModel":
        """从定时任务领域模型构建ORM模型

        Args:
            task: 任务对象
        """
        return cls(
            **task.model_dump(
                mode="python",
                exclude={"created_at", "updated_at"},
            )
        )

    def to_domain(self) -> ScheduledTask:
        """将ORM模型转换为领域模型"""
        return ScheduledTask.model_validate(self, from_attributes=True)

    def update_from_domain(self, task: ScheduledTask) -> None:
        """从领域模型更新ORM数据

        Args:
            task: 任务对象
        """
        data = task.model_dump(
            mode="python",
            exclude={"id", "created_at", "updated_at"},
        )
        for field, value in data.items():
            setattr(self, field, value)


class TemplateTaskModel(Base):
    """模板任务ORM模型"""
    __tablename__ = "template_tasks"
    __table_args__ = (
        PrimaryKeyConstraint("id", name="pk_template_tasks_id"),
    )

    id: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    user_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        server_default=text("''::text"),
    )
    message: Mapped[str] = mapped_column(Text, nullable=False)
    attachments: Mapped[List[str]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'[]'::jsonb"),
    )
    last_triggered_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP(0)"),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        onupdate=datetime.now,
        server_default=text("CURRENT_TIMESTAMP(0)"),
    )

    @classmethod
    def from_domain(cls, task: TemplateTask) -> "TemplateTaskModel":
        """从模板任务领域模型构建ORM模型

        Args:
            task: 任务对象
        """
        return cls(
            **task.model_dump(
                mode="python",
                exclude={"created_at", "updated_at"},
            )
        )

    def to_domain(self) -> TemplateTask:
        """将ORM模型转换为领域模型"""
        return TemplateTask.model_validate(self, from_attributes=True)

    def update_from_domain(self, task: TemplateTask) -> None:
        """从领域模型更新ORM数据

        Args:
            task: 任务对象
        """
        data = task.model_dump(
            mode="python",
            exclude={"id", "created_at", "updated_at"},
        )
        for field, value in data.items():
            setattr(self, field, value)


class RoutineModel(Base):
    """例程ORM模型(Q5: 会话轨迹固化为可调度任务模板)"""
    __tablename__ = "routines"
    __table_args__ = (
        PrimaryKeyConstraint("id", name="pk_routines_id"),
        Index("ix_routines_user", "user_id"),
    )

    id: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    user_id: Mapped[str] = mapped_column(String(255), nullable=False)
    name: Mapped[str] = mapped_column(String(50), nullable=False)
    description: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        server_default=text("''::text"),
    )
    template: Mapped[str] = mapped_column(Text, nullable=False)
    slots: Mapped[List[dict]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'[]'::jsonb"),
    )
    steps_digest: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        server_default=text("''::text"),
    )
    source_session_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("true"),
    )
    version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("1"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP(0)"),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        onupdate=datetime.now,
        server_default=text("CURRENT_TIMESTAMP(0)"),
    )

    @classmethod
    def from_domain(cls, routine: Routine) -> "RoutineModel":
        """从例程领域模型构建ORM模型(slots子模型序列化为JSONB)

        Args:
            routine: 例行任务
        """
        data = routine.model_dump(mode="python", exclude={"created_at", "updated_at"})
        data["slots"] = [s.model_dump(mode="python") if isinstance(s, RoutineSlot) else s for s in routine.slots]
        return cls(**data)

    def to_domain(self) -> Routine:
        """将ORM模型转换为领域模型(slots JSONB反序列化为槽位子模型)"""
        data = {
            "id": self.id, "user_id": self.user_id, "name": self.name,
            "description": self.description, "template": self.template,
            "slots": [RoutineSlot.model_validate(s) for s in (self.slots or [])],
            "steps_digest": self.steps_digest,
            "source_session_id": self.source_session_id,
            "enabled": self.enabled, "version": self.version,
            "created_at": self.created_at, "updated_at": self.updated_at,
        }
        return Routine.model_validate(data)

    def update_from_domain(self, routine: Routine) -> None:
        """从领域模型更新ORM数据(变更递增version由应用层维护,此处只写值)

        Args:
            routine: 例行任务
        """
        self.user_id = routine.user_id
        self.name = routine.name
        self.description = routine.description
        self.template = routine.template
        self.slots = [s.model_dump(mode="python") if isinstance(s, RoutineSlot) else s for s in routine.slots]
        self.steps_digest = routine.steps_digest
        self.source_session_id = routine.source_session_id
        self.enabled = routine.enabled
        self.version = routine.version


class TaskExecutionModel(Base):
    """任务执行记录ORM模型"""
    __tablename__ = "task_executions"
    __table_args__ = (
        PrimaryKeyConstraint("id", name="pk_task_executions_id"),
        # 租约过期回收扫描: WHERE status='running' AND lease_expires_at < now
        Index("ix_task_executions_status_lease", "status", "lease_expires_at"),
    )

    id: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    task_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    task_type: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    task_name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        server_default=text("''"),
    )
    user_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    session_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    trigger_type: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'manual'"),
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'running'"),
    )
    message_snapshot: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        server_default=text("''::text"),
    )
    attachments_snapshot: Mapped[List[str]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'[]'::jsonb"),
    )
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # 执行归属与租约(多副本孤儿回收依据): worker_id标识执行进程, lease_expires_at由心跳续期
    worker_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    lease_expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP(0)"),
    )

    @classmethod
    def from_domain(cls, execution: TaskExecution) -> "TaskExecutionModel":
        """从执行记录领域模型构建ORM模型

        注意: started_at/finished_at 不可排除, 否则执行完成时间无法持久化(§2.6-2)。

        Args:
            execution: 执行
        """
        return cls(
            **execution.model_dump(
                mode="python",
                exclude={"created_at"},
            )
        )

    def to_domain(self) -> TaskExecution:
        """将ORM模型转换为领域模型"""
        return TaskExecution.model_validate(self, from_attributes=True)

    def update_from_domain(self, execution: TaskExecution) -> None:
        """从领域模型更新ORM数据

        注意: started_at/finished_at 必须包含, 否则执行完成时间无法持久化(§2.6-2)。

        Args:
            execution: 执行
        """
        data = execution.model_dump(
            mode="python",
            exclude={"id", "created_at"},
        )
        for field, value in data.items():
            setattr(self, field, value)