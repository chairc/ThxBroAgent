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

"""会话排队消息领域模型

P1-3 排队执行: 会话已有活跃轮次时, 新用户消息进入持久化队列, 当前轮结束后
按 FIFO 自动执行。状态迁移与退避规则固化在域层纯函数中, 便于单测与复用。
"""
from datetime import datetime
from enum import Enum
from typing import Dict, FrozenSet, List, Optional

from pydantic import BaseModel, Field

PREVIEW_MAX_CHARS = 80


class QueuedMessageStatus(str, Enum):
    """排队消息状态"""

    QUEUED = "queued"        # 等待派发
    CLAIMED = "claimed"      # 已被某个执行者取得执行权(短窗口)
    RUNNING = "running"      # 本轮已开始执行
    DONE = "done"            # 本轮执行结束(不代表本轮成功)
    CANCELED = "canceled"    # 用户取消
    EXPIRED = "expired"      # 排队超时
    FAILED = "failed"        # 派发失败/执行者丢失


ACTIVE_STATUSES: FrozenSet[QueuedMessageStatus] = frozenset({
    QueuedMessageStatus.QUEUED,
    QueuedMessageStatus.CLAIMED,
    QueuedMessageStatus.RUNNING,
})

CANCELABLE_STATUSES: FrozenSet[QueuedMessageStatus] = frozenset({
    QueuedMessageStatus.QUEUED,
    QueuedMessageStatus.CLAIMED,
})

_ALLOWED_TRANSITIONS: Dict[QueuedMessageStatus, FrozenSet[QueuedMessageStatus]] = {
    QueuedMessageStatus.QUEUED: frozenset({
        QueuedMessageStatus.CLAIMED,
        QueuedMessageStatus.CANCELED,
        QueuedMessageStatus.EXPIRED,
    }),
    QueuedMessageStatus.CLAIMED: frozenset({
        QueuedMessageStatus.RUNNING,
        QueuedMessageStatus.QUEUED,   # 抢占失败/实例丢失后回队
        QueuedMessageStatus.CANCELED,
        QueuedMessageStatus.FAILED,
    }),
    QueuedMessageStatus.RUNNING: frozenset({
        QueuedMessageStatus.DONE,
        QueuedMessageStatus.FAILED,
        QueuedMessageStatus.QUEUED,   # 执行者崩溃后回收
    }),
    QueuedMessageStatus.DONE: frozenset(),
    QueuedMessageStatus.CANCELED: frozenset(),
    QueuedMessageStatus.EXPIRED: frozenset(),
    QueuedMessageStatus.FAILED: frozenset(),
}


def assert_transition(current: QueuedMessageStatus, target: QueuedMessageStatus) -> None:
    """校验状态迁移合法, 非法迁移抛 ValueError(防止仓储层写出脏状态)

    Args:
        current: 当前值
        target: 目标
    """
    if target not in _ALLOWED_TRANSITIONS[current]:
        raise ValueError(f"illegal queue transition: {current.value} -> {target.value}")


def can_cancel(status: QueuedMessageStatus) -> bool:
    """仅尚未开始执行的消息可取消

    Args:
        status: 状态
    """
    return status in CANCELABLE_STATUSES


def dispatch_backoff_seconds(attempts: int) -> int:
    """执行者丢失后的退避: 30s 起, 每次递增, 上限 300s

    Args:
        attempts: 尝试
    """
    return min(30 * max(attempts, 1), 300)


def conflict_backoff_seconds() -> int:
    """派发冲突(会话仍忙/抢锁失败)后的短退避"""
    return 5


def build_preview(message: str, limit: int = PREVIEW_MAX_CHARS) -> str:
    """生成排队条展示用摘要: 压缩空白并按字符截断

    Args:
        message: 消息内容
        limit: 数量上限
    """
    text = " ".join((message or "").split())
    if len(text) <= limit:
        return text
    return text[:limit] + "…"


def position_of(count_before: int) -> int:
    """排队位次(1=下一个执行)

    Args:
        count_before: 变更前数量
    """
    return max(count_before, 0) + 1


class QueueLimitExceeded(Exception):
    """排队上限拒绝(维度: session/user/global)"""

    def __init__(self, dimension: str):
        self.dimension = dimension
        super().__init__(f"queue limit exceeded: {dimension}")


class QueueDispatchConflict(Exception):
    """派发起点冲突: 会话已有另一轮在运行, 本次应回队而非执行"""

    def __init__(self, session_id: str):
        self.session_id = session_id
        super().__init__(f"session already running: {session_id}")


class QueuedMessagePayload(BaseModel):
    """入队时快照的本轮参数(派发时原样回放)"""

    message: str
    attachment_ids: List[str] = Field(default_factory=list)
    skill_ids: List[str] = Field(default_factory=list)
    local_approval_mode: Optional[str] = None
    local_workspace_dirs: List[str] = Field(default_factory=list)
    client_origin: Optional[str] = None
    # 消息级模型选择: 排队快照并派发时原样回放(None=部署主模型)
    model_id: Optional[str] = None


class QueuedMessage(BaseModel):
    """排队消息领域模型"""

    id: str
    seq: Optional[int] = None
    session_id: str
    user_id: str
    status: QueuedMessageStatus = QueuedMessageStatus.QUEUED
    payload: QueuedMessagePayload
    attempts: int = 0
    available_at: Optional[datetime] = None
    claim_owner: Optional[str] = None
    claim_expires_at: Optional[datetime] = None
    last_error: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None

    def preview(self) -> str:
        """排队条展示摘要"""
        return build_preview(self.payload.message)