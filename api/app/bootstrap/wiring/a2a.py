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

"""A2A 入站协议服务装配。

组合根（bootstrap）职责：只负责对象构造与生命周期编排，不含业务规则。
迁移自 app/interfaces/service_dependencies.py（202611-api-business-layout T2）。
"""
import logging
from typing import TYPE_CHECKING

from app.bootstrap.wiring.agents import get_agent_service
from app.bootstrap.wiring.sessions import get_session_service
from app.infrastructure.storage.postgres import get_uow
from app.infrastructure.storage.redis import get_redis

if TYPE_CHECKING:
    from app.application.a2a.service import A2AInboundService

logger = logging.getLogger(__name__)


async def get_a2a_inbound_service() -> "A2AInboundService":
    """获取 A2A 入站服务(U5; 路由层用 A2A_INBOUND_MODE 守卫)"""
    from app.application.a2a.service import A2AInboundService

    redis_client = None
    try:
        redis_client = get_redis().client
    except Exception:  # Redis 未初始化时降级：跳过客户端级限流
        redis_client = None
    return A2AInboundService(
        uow_factory=get_uow,
        session_service=get_session_service(),
        agent_service=await get_agent_service(),
        redis_client=redis_client,
    )
