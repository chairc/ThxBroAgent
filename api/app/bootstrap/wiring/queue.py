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

"""同会话排队执行服务装配（开关关闭时零副作用）。

组合根（bootstrap）职责：只负责对象构造与生命周期编排，不含业务规则。
迁移自 app/interfaces/service_dependencies.py（202611-api-business-layout T2）。
"""
import logging
from typing import TYPE_CHECKING, Optional

from app.bootstrap.wiring.agents import get_agent_service
from app.core.config import get_settings
from app.infrastructure.storage.postgres import get_uow

if TYPE_CHECKING:
    from app.application.agents.queued_execution.service import QueuedExecutionService

logger = logging.getLogger(__name__)
settings = get_settings()


# ==================== 同会话排队执行(P1-3, 单例管理) ====================
# 开关关闭时不创建单例: 派发循环、入队路径、队列接口全部不存在, 行为与现状逐项一致。
_QUEUED_EXECUTION_UNINITIALIZED = object()
_queued_execution_singleton: Optional["QueuedExecutionService"] = _QUEUED_EXECUTION_UNINITIALIZED  # type: ignore[assignment]


async def get_queued_execution_service() -> Optional["QueuedExecutionService"]:
    """获取排队执行服务单例(开关关闭返回 None)"""
    global _queued_execution_singleton
    if _queued_execution_singleton is not _QUEUED_EXECUTION_UNINITIALIZED:
        return _queued_execution_singleton

    from app.application.agents.queued_execution.service import QueuedExecutionService
    from app.core.features import is_queued_execution_enabled

    if not is_queued_execution_enabled():
        _queued_execution_singleton = None
        return None

    service = QueuedExecutionService(
        uow_factory=get_uow,
        max_per_session=settings.queue_max_per_session,
        max_per_user=settings.queue_max_per_user,
        max_total=settings.queue_max_total,
        item_ttl_seconds=settings.queue_item_ttl_seconds,
        dispatch_interval_seconds=settings.queue_dispatch_interval_seconds,
        dispatch_batch=settings.queue_dispatch_batch,
        claim_lease_seconds=settings.queue_claim_lease_seconds,
        max_attempts=settings.queue_max_attempts,
        retention_days=settings.queue_retention_days,
    )
    # 以 provider 形式解析当前 AgentService, 兼容配置热更新导致的实例重建
    service.bind_agent_provider(get_agent_service)
    _queued_execution_singleton = service
    logger.info("Queued execution service singleton created")
    return service


async def start_queued_execution() -> None:
    """启动本进程派发循环(开关关闭时无操作)"""
    service = await get_queued_execution_service()
    if service is not None:
        service.start()


async def shutdown_queued_execution() -> None:
    """停止派发循环并等待在途派发收尾"""
    service = await get_queued_execution_service()
    if service is not None:
        await service.stop()
