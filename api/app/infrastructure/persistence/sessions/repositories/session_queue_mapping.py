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

"""会话队列持久化适配器的状态集合与领域映射。"""
from typing import Any, Dict

from app.domain.sessions.models.session_queue import (
    ACTIVE_STATUSES,
    QueuedMessage,
    QueuedMessagePayload,
    QueuedMessageStatus,
)
from app.infrastructure.persistence.sessions.models.session_message_queue import SessionMessageQueueModel


_MODEL = SessionMessageQueueModel

_ACTIVE_VALUES = tuple(status.value for status in ACTIVE_STATUSES)

_BUSY_VALUES = (
    QueuedMessageStatus.CLAIMED.value,
    QueuedMessageStatus.RUNNING.value,
)

_TERMINAL_VALUES = tuple(
    status.value for status in QueuedMessageStatus if status not in ACTIVE_STATUSES
)

_CANCELABLE_VALUES = (
    QueuedMessageStatus.QUEUED.value,
    QueuedMessageStatus.CLAIMED.value,
)

_QUEUE_COLUMNS = tuple(_MODEL.__table__.columns)


def _to_domain(row: Any) -> QueuedMessage:
    """行/映射 -> 领域模型"""
    data: Dict[str, Any] = row if isinstance(row, dict) else dict(row)
    return QueuedMessage(
        id=data["id"],
        seq=data.get("seq"),
        session_id=data["session_id"],
        user_id=data["user_id"],
        status=QueuedMessageStatus(data["status"]),
        payload=QueuedMessagePayload.model_validate(data.get("payload") or {}),
        attempts=data.get("attempts") or 0,
        available_at=data.get("available_at"),
        claim_owner=data.get("claim_owner"),
        claim_expires_at=data.get("claim_expires_at"),
        last_error=data.get("last_error"),
        created_at=data.get("created_at"),
        updated_at=data.get("updated_at"),
        started_at=data.get("started_at"),
        finished_at=data.get("finished_at"),
    )


def _row_to_domain(row: Any) -> QueuedMessage:
    """RowMapping -> 领域模型"""
    return _to_domain({column.name: row[column.name] for column in _QUEUE_COLUMNS})
