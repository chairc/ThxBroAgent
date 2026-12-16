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

"""会话域装配：会话服务、任务账本、唤醒、Worker 派生、分叉。

组合根（bootstrap）职责：只负责对象构造与生命周期编排，不含业务规则。
迁移自 app/interfaces/service_dependencies.py（202611-api-business-layout T2）。
"""
import logging
from typing import Optional

from app.application.sessions.fork.service import SessionForkService
from app.application.sessions.lifecycle.service import SessionService
from app.application.sessions.wake.service import SessionWakeService
from app.application.sessions.ledger.service import TaskLedgerService
from app.application.sessions.worker.service import WorkerSessionService
from app.bootstrap.wiring.agents import get_agent_service
from app.bootstrap.wiring.config import get_file_app_config_repository
from app.infrastructure.external.sandbox.docker_sandbox import DockerSandbox
from app.infrastructure.storage.async_handle_registry import RedisAsyncHandleRegistry
from app.infrastructure.storage.postgres import get_uow

logger = logging.getLogger(__name__)


def get_session_service() -> SessionService:
    # 1.获取应用配置(读取配置需要实时获取,所以不配置缓存)
    # file_presentation_config为可选注入(外置),None时使用默认配置
    """获取会话服务
    """
    app_config_repository = get_file_app_config_repository()
    app_config = app_config_repository.load()
    # 2.构建会话服务并返回
    return SessionService(
        uow_factory=get_uow,
        sandbox_cls=DockerSandbox,
        file_presentation_config=app_config.file_presentation_config,
    )


def get_task_ledger_service() -> TaskLedgerService:
    """获取任务账本服务(只读聚合, 仅返回当前登录用户自身数据)"""
    return TaskLedgerService(uow_factory=get_uow)


# ==================== 会话唤醒服务(单例管理, E3回流唤醒+B3事件直通共用) ====================
_SESSION_WAKE_UNINITIALIZED = object()
_session_wake_singleton: Optional["SessionWakeService"] = _SESSION_WAKE_UNINITIALIZED  # type: ignore[assignment]


async def get_session_wake_service() -> "SessionWakeService":
    """获取会话唤醒服务单例(进程级, 惰性初始化)

    持有AgentService/句柄注册表/回调管理器, 供沙箱回调端点(E3回流唤醒)
    与webhook直通(B3)消费;句柄绑定即开关(未绑定的回调claim落空,
    零额外开销),无需独立配置读取。
    """
    global _session_wake_singleton
    if _session_wake_singleton is not _SESSION_WAKE_UNINITIALIZED:
        return _session_wake_singleton  # type: ignore[return-value]
    from app.application.sessions.wake.service import SessionWakeService
    from app.infrastructure.external.task_callback import RedisStreamTaskCallbackManager

    _session_wake_singleton = SessionWakeService(
        agent_service=await get_agent_service(),
        uow_factory=get_uow,
        registry=RedisAsyncHandleRegistry(),
        callback_manager=RedisStreamTaskCallbackManager(),
    )
    logger.info("SessionWakeService singleton created (E3 reflow wake-up + event passthrough)")
    return _session_wake_singleton


# ==================== Worker派生会话服务(S1, 惰性单例) ====================
_WORKER_SERVICE_UNINITIALIZED = object()
_worker_service_singleton: Optional[object] = _WORKER_SERVICE_UNINITIALIZED  # type: ignore[assignment]


async def get_worker_session_service() -> "WorkerSessionService":
    """获取Worker派生会话服务单例(进程级, 惰性初始化)

    持有AgentService(chat管道)/SessionService(派生会话创建),供
    delegate_workers工具的spawn闭包消费(对齐get_session_wake_service
    惰性解析惯例,避免agent_service构建期循环依赖)。
    """
    global _worker_service_singleton
    if _worker_service_singleton is not _WORKER_SERVICE_UNINITIALIZED:
        return _worker_service_singleton  # type: ignore[return-value]
    from app.application.sessions.worker.service import WorkerSessionService

    _worker_service_singleton = WorkerSessionService(
        uow_factory=get_uow,
        session_service=get_session_service(),
        agent_service=await get_agent_service(),
        # 文件级回流存储通道(复用agent_service同款对象存储适配器)
        file_storage=getattr(await get_agent_service(), "_file_storage", None),
    )
    logger.info("WorkerSessionService singleton created (S1 Coordinator-Worker derived execution)")
    return _worker_service_singleton


# ==================== 会话分叉服务(S2, 惰性单例) ====================
_FORK_SERVICE_UNINITIALIZED = object()
_fork_service_singleton: Optional[object] = _FORK_SERVICE_UNINITIALIZED  # type: ignore[assignment]


async def get_session_fork_service() -> "SessionForkService":
    """获取会话分叉服务单例(进程级, 惰性初始化)

    持有AgentService(resume后台驱动),供会话分叉端点(S2 fork_session)
    消费;分叉会话是普通用户会话,列表/配额/属主校验复用既有仓储查询。
    """
    global _fork_service_singleton
    if _fork_service_singleton is not _FORK_SERVICE_UNINITIALIZED:
        return _fork_service_singleton  # type: ignore[return-value]
    from app.application.sessions.fork.service import SessionForkService

    _fork_service_singleton = SessionForkService(
        uow_factory=get_uow,
        agent_service=await get_agent_service(),
    )
    logger.info("SessionForkService singleton created (S2 trajectory replay and fork)")
    return _fork_service_singleton