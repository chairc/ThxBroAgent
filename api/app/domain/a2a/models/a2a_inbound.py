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

"""A2A 入站领域模型（U5）

职责边界：
- 只描述入站凭证与异步任务的身份/状态契约，不含 HTTP 与数据库细节；
- 凭证明文永远不进入本模块的数据结构（仅哈希）；
- 任务状态机固定为：queued → running → completed/failed/canceled/timed_out，
  终态集合之外的状态不允许再迁移。
"""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Dict, Optional

from pydantic import BaseModel, Field


class A2AInboundScheme(str, Enum):
    """入站鉴权方式（三选一）"""

    BEARER = "bearer"
    API_KEY = "api_key"
    HMAC = "hmac"


class A2AInboundClientStatus(str, Enum):
    """凭证状态"""

    ACTIVE = "active"
    REVOKED = "revoked"


class A2AInboundTaskStatus(str, Enum):
    """异步任务状态"""

    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELED = "canceled"
    TIMED_OUT = "timed_out"


#: 终态：到达后任务不再执行，也不允许再迁移
TERMINAL_TASK_STATUSES = frozenset({
    A2AInboundTaskStatus.COMPLETED,
    A2AInboundTaskStatus.FAILED,
    A2AInboundTaskStatus.CANCELED,
    A2AInboundTaskStatus.TIMED_OUT,
})

#: 活跃态：计入单 Bot 并发上限
ACTIVE_TASK_STATUSES = frozenset({
    A2AInboundTaskStatus.QUEUED,
    A2AInboundTaskStatus.RUNNING,
})


class A2AInboundClient(BaseModel):
    """入站凭证（不含明文）"""

    id: str
    bot_id: str
    name: str = ""
    scheme: A2AInboundScheme
    key_id: str
    status: A2AInboundClientStatus = A2AInboundClientStatus.ACTIVE
    created_by: str = ""
    created_at: Optional[datetime] = None
    revoked_at: Optional[datetime] = None
    last_used_at: Optional[datetime] = None


class A2AInboundTask(BaseModel):
    """入站异步任务"""

    id: str
    bot_id: str
    bot_version_id: Optional[str] = None
    client_id: str
    client_message_id: str
    session_id: Optional[str] = None
    status: A2AInboundTaskStatus = A2AInboundTaskStatus.QUEUED
    request: Dict[str, Any] = Field(default_factory=dict)
    result_text: Optional[str] = None
    error_code: Optional[str] = None
    error_message: Optional[str] = None
    timeout_seconds: int = 300
    created_at: Optional[datetime] = None
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    # U6 租约：持有执行权的实例与租约到期时间（内部字段，不对外返回）
    claimed_by: Optional[str] = None
    lease_expires_at: Optional[datetime] = None

    @property
    def is_terminal(self) -> bool:
        """判断是否终态
        """
        return self.status in TERMINAL_TASK_STATUSES

    def to_public_dict(self) -> Dict[str, Any]:
        """对外任务视图（不返回 client_id 等内部标识）"""
        payload: Dict[str, Any] = {
            "id": self.id,
            "bot_id": self.bot_id,
            "client_message_id": self.client_message_id,
            "status": self.status.value,
            "timeout_seconds": self.timeout_seconds,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "finished_at": self.finished_at.isoformat() if self.finished_at else None,
        }
        if self.status is A2AInboundTaskStatus.COMPLETED:
            payload["result"] = {"text": self.result_text or ""}
        if self.status in (
                A2AInboundTaskStatus.FAILED, A2AInboundTaskStatus.TIMED_OUT,
        ):
            payload["error"] = {
                "code": self.error_code or "A2A_TASK_FAILED",
                "message": self.error_message or "Task execution failed",
            }
        return payload