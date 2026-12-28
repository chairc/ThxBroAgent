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

"""A2A 入站服务（U5）

边界：
- 只复用 `AgentService.chat` 的公开生成器与 `SessionService.create_session`，
  不触碰 `agent_task_runner.py` 内部；
- Card 由 `BotRuntimeProfile`（与执行期同一解析器）生成，不读取 `card_json`，
  从结构上保证“Card 与 bot_versions.config 一致”，不存在第二份能力声明；
- 凭证只保存 SHA-256 哈希；HMAC 的签名密钥由客户端用 `sha256(secret)` 派生，
  服务端直接用存储的哈希校验（详见 `_verify_hmac`）；
- 幂等/并发/超时的数据面保证见 `db_a2a_inbound_repository.py`。

错误响应统一为 `A2AInboundError`，路由层转换为机器可读 JSON。
本模块为门面：职责按认证、Card、凭证、限流、协议编排与任务执行拆分到
同目录 Mixin，对外保持原导入路径、类名、方法签名与错误语义。
"""
from __future__ import annotations

import asyncio
from typing import Callable, Dict, List, Optional

from app.application.a2a.a2a_auth_mixin import A2AAuthMixin
from app.application.a2a.a2a_card_mixin import A2ACardMixin
from app.application.a2a.a2a_credentials_mixin import A2ACredentialMixin
from app.application.a2a.a2a_execution_mixin import A2AExecutionMixin
from app.application.a2a.a2a_protocol_mixin import A2AProtocolMixin
from app.application.a2a.a2a_rate_limit_mixin import A2ARateLimitMixin
from app.application.a2a.a2a_shared import (  # noqa: F401 兼容再导出
    A2AInboundError,
    InboundIdentity,
    _WORKER_ID,
)
from app.domain.ports.storage.uow import IUnitOfWork


class A2AInboundService(
        A2ACardMixin,
        A2ACredentialMixin,
        A2AAuthMixin,
        A2AProtocolMixin,
        A2AExecutionMixin,
        A2ARateLimitMixin,
):
    """入站 Agent Card / 凭证 / 异步任务"""

    def __init__(
            self,
            uow_factory: Callable[[], IUnitOfWork],
            session_service,
            agent_service,
            redis_client=None,
    ) -> None:
        self._uow_factory = uow_factory
        self._session_service = session_service
        self._agent_service = agent_service
        self._redis = redis_client
        self._last_purge_at = 0.0
        self._worker_id = _WORKER_ID
        # 进程内兜底限流：client_id -> [tokens, last_refill_monotonic]
        self._local_buckets: Dict[str, List[float]] = {}
        self._reclaimer_task: Optional[asyncio.Task] = None
