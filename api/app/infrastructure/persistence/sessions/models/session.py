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

"""会话 ORM 模型。

映射会话表及 JSONB 事件/文件/记忆字段，并提供领域模型转换。
"""
import uuid
from datetime import datetime
from typing import List, Dict, Any

from sqlalchemy import (
    String,
    Integer,
    DateTime,
    Text,
    text,
    PrimaryKeyConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.persistence.base import Base
from app.core.timeutil import utc_now
from app.domain.sessions.models.session import Session


class SessionModel(Base):
    """会话ORM模型"""
    __tablename__ = "sessions"
    __table_args__ = (
        PrimaryKeyConstraint("id", name="pk_sessions_id"),
    )

    id: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )  # 会话id
    user_id: Mapped[str] = mapped_column(String(255), nullable=True, index=True)  # 用户id
    sandbox_id: Mapped[str] = mapped_column(String(255), nullable=True)  # 沙箱id
    task_id: Mapped[str] = mapped_column(String(255), nullable=True)  # 运行时Agent任务id(任务实例生命周期管理)
    automation_task_id: Mapped[str] = mapped_column(String(255), nullable=True, index=True)  # 自动化任务id(定时/模板任务触发时设置,用于会话列表合并展示)
    automation_task_type: Mapped[str] = mapped_column(String(50), nullable=True)  # 自动化任务类型(scheduled/template, 区分会话列表展示图标与标签)
    # S1 Coordinator-Worker: 父会话id(非空=Worker派生会话,不出现在用户会话列表;
    # 独立事件流/沙箱/预算,由父会话delegate_workers工具派生并聚合摘要)
    parent_session_id: Mapped[str] = mapped_column(String(64), nullable=True, index=True)
    # S2 轨迹回放与分叉: 溯源源会话与分叉锚点事件(锚点前的前缀已复制进本会话;
    # 分叉会话为普通用户会话,进列表/占配额,与Worker派生语义隔离)
    forked_from_session_id: Mapped[str] = mapped_column(String(64), nullable=True, index=True)
    fork_anchor_event_id: Mapped[str] = mapped_column(String(64), nullable=True)
    project_id: Mapped[str] = mapped_column(String(255), nullable=True, index=True)  # 项目id(会话归属的项目)
    # U2 Bot 绑定: 版本在会话创建时固定(bot_version_id), 不随 Bot 发布新版本漂移
    bot_id: Mapped[str] = mapped_column(String(36), nullable=True, index=True)
    bot_version_id: Mapped[str] = mapped_column(String(36), nullable=True)
    bot_mode: Mapped[str] = mapped_column(String(16), nullable=True)
    origin: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'user'"),
    )
    title: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        server_default=text("''::character varying"),
    )  # 会话标题
    unread_message_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("0"),
    )  # 未读消息数
    latest_message: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        server_default=text("''::text"),
    )  # 最后一条消息
    latest_message_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=True,
    )  # 最后一条消息时间
    # 轮次信号(账本跨会话展示用): 写入侧由 add_event 按事件语义固化, 读取侧只取标量。
    # 两列语义互斥, 同一轮次最多一列非空; NULL=原因不可得, 展示层保持空态不推断。
    wait_reason: Mapped[str] = mapped_column(
        Text,
        nullable=True,
    )  # 本轮等待原因(等待用户回答/后台任务/重新登录)
    failure_summary: Mapped[str] = mapped_column(
        Text,
        nullable=True,
    )  # 本轮失败摘要(用户可见文案)
    events: Mapped[List[Dict[str, Any]]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'[]'::jsonb"),
    )  # 事件列表
    files: Mapped[List[Dict[str, Any]]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'[]'::jsonb"),
    )
    kb_ids: Mapped[List[str]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'[]'::jsonb"),
    )  # 会话挂载的知识库id白名单(空=全部启用库)
    memories: Mapped[Dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'{}'::jsonb"),
    )  # 会话两个Agent的记忆
    status: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        server_default=text("''::character varying"),
    )  # 会话状态
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        # 与 created_at(server_default CURRENT_TIMESTAMP=UTC)同基准:
        # 写本地 datetime.now() 会让同行两列相差8小时, 并破坏
        # get_stale_sessions 的 UTC 阈值比较
        onupdate=utc_now,
        server_default=text("CURRENT_TIMESTAMP(0)"),
    )  # 更新时间
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP(0)"),
    )  # 创建时间

    @classmethod
    def from_domain(cls, session: Session) -> "SessionModel":
        """从领域模型构建 ORM 模型

        Args:
            session: 会话领域对象
        """
        return cls(
            # 1.基础字段: 使用BaseModel提供的python字典转换格式
            **session.model_dump(
                mode="python",
                exclude={"memories", "files", "events", "updated_at", "created_at"},
            ),
            # 2.复杂字段: 使用BaseModel提供的json字典转换格式
            **session.model_dump(
                mode="json",
                include={"memories", "files", "events"},
            )
        )

    def to_domain(self) -> Session:
        """将会话ORM模型转换成领域模型"""
        return Session.model_validate(self, from_attributes=True)

    def update_from_domain(self, session: Session) -> None:
        """用领域模型更新 ORM 字段

        Args:
            session: 会话领域对象
        """
        # 仅更新标量字段,排除由原子方法管理的大字段(events/files/memories)
        # 以及由DB管理的元数据字段(updated_at/created_at)
        base_data = session.model_dump(
            mode="python",
            exclude={"memories", "files", "events", "updated_at", "created_at"},
        )
        for field, value in base_data.items():
            setattr(self, field, value)
