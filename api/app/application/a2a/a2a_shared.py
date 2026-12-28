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

"""A2A 入站服务共享常量、协议错误与进程级辅助。

供各职责 Mixin 共用，避免跨模块循环依赖；对外仍由
`app.application.a2a.service` 统一再导出。
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import logging
import os
import socket
import uuid
from dataclasses import dataclass

from app.domain.a2a.models.a2a_inbound import A2AInboundClient
from app.domain.bots.models.bot import BotDescriptor, BotVersionSnapshot
from app.domain.identity.models.user import User

audit_logger = logging.getLogger("bot.audit")

_PINNABLE_VERSION_STATUS = "published"
_TOKEN_SEPARATOR = "."
_HMAC_SIGNATURE_LABEL = "A2A-HMAC-SHA256"

# 后台执行任务强引用（防止事件循环回收未完成协程）
_BACKGROUND_TASKS: set[asyncio.Task] = set()

#: 当前进程作为执行副本的身份（仅用于租约归属判定，不对外暴露）
_WORKER_ID = f"{socket.gethostname()}:{os.getpid()}:{uuid.uuid4().hex[:8]}"

#: 进程内兜底令牌桶清理阈值（避免客户端数量增长导致内存无界）
_LOCAL_BUCKET_PRUNE_THRESHOLD = 4096
_LOCAL_BUCKET_IDLE_SECONDS = 120.0


def _role_value(user: User) -> str:
    return user.role.value if hasattr(user.role, "value") else str(user.role)


class A2AInboundError(Exception):
    """入站协议错误（路由层转为机器可读 JSON）"""

    def __init__(
            self,
            status_code: int,
            code: str,
            message: str,
            retryable: bool = False,
    ) -> None:
        self.status_code = status_code
        self.code = code
        self.message = message
        self.retryable = retryable
        super().__init__(message)


@dataclass(frozen=True)
class InboundIdentity:
    """鉴权通过后的调用身份（不含凭证明文）"""

    client: A2AInboundClient
    bot: BotDescriptor
    version: BotVersionSnapshot


def _sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _constant_time_equal(left: str, right: str) -> bool:
    return hmac.compare_digest(left or "", right or "")


def _spawn_background(coro) -> None:
    task = asyncio.create_task(coro)
    _BACKGROUND_TASKS.add(task)
    task.add_done_callback(_BACKGROUND_TASKS.discard)
