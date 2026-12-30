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

"""自动化域装配：任务执行器/调度器/MCP 事件订阅/语义过滤/例程服务。

组合根（bootstrap）职责：只负责对象构造与生命周期编排，不含业务规则。
迁移自 app/interfaces/service_dependencies.py（202611-api-business-layout T2）。
"""
import logging
from typing import TYPE_CHECKING, Any, Dict, Optional

from app.application.automation.service import AutomationService
from app.application.automation.scheduling.executor import TaskExecutor
from app.application.automation.scheduling.scheduler import TaskScheduler
from app.bootstrap.wiring.agents import _load_mcp_config_from_db, get_agent_service
from app.bootstrap.wiring.config import get_file_app_config_repository
from app.bootstrap.wiring.models import resolve_lightweight_llm_chain
from app.bootstrap.wiring.sessions import get_session_service, get_session_wake_service
from app.infrastructure.storage.postgres import get_uow
from app.infrastructure.storage.redis import get_redis
from app.infrastructure.storage.redis_task_change_bus import RedisTaskChangeBus

if TYPE_CHECKING:
    from app.application.automation.events.mcp_subscriber import MCPEventSubscriber
    from app.domain.app_config.models.app_config import AutomationConfig

logger = logging.getLogger(__name__)


# ==================== 自动化任务模块(单例管理) ====================
# TaskExecutor/TaskScheduler为进程级单例, 长期持有SessionService,
# AgentService通过提供者惰性解析(未配置模型时执行器仍可构建, 任务列表/调度不受阻,
# 仅实际触发对话时解析并报未配置模型)。使用哨兵对象区分"未初始化"与"初始化为None"。
_AUTOMATION_UNINITIALIZED = object()
_task_executor_singleton: Optional[TaskExecutor] = _AUTOMATION_UNINITIALIZED  # type: ignore[assignment]
_task_scheduler_singleton: Optional[TaskScheduler] = _AUTOMATION_UNINITIALIZED  # type: ignore[assignment]


def _load_automation_config() -> "AutomationConfig":
    """加载自动化任务配置(从app_config)"""
    from app.domain.app_config.models.app_config import AutomationConfig
    app_config = get_file_app_config_repository().load()
    return app_config.automation_config or AutomationConfig()


async def get_task_executor() -> TaskExecutor:
    """获取任务执行器单例(进程级, 惰性初始化)

    长期持有SessionService实例; AgentService经提供者惰性解析,
    避免未配置模型时执行器/调度器构建失败导致自动化相关页面不可用。
    调度器与路由共用同一执行器实例。
    多副本互斥由DB原子认领(claim_running)+执行租约保证, 不再依赖调度器侧锁。
    """
    global _task_executor_singleton
    if _task_executor_singleton is not _AUTOMATION_UNINITIALIZED:
        return _task_executor_singleton  # type: ignore[return-value]

    config = _load_automation_config()
    _task_executor_singleton = TaskExecutor(
        uow_factory=get_uow,
        session_service=get_session_service(),
        agent_service=None,
        config=config,
        routine_service_provider=get_routine_service,
        agent_service_provider=get_agent_service,
    )
    logger.info("TaskExecutor singleton initialized (DB atomic claim + execution lease)")
    return _task_executor_singleton  # type: ignore[return-value]


async def get_task_scheduler() -> TaskScheduler:
    """获取任务调度器单例(进程级, 惰性初始化)

    调度器持有TaskExecutor引用, 在lifespan中启动/关闭。
    change_bus用于跨副本广播任务变更, 保证各副本内存排程一致。
    """
    global _task_scheduler_singleton
    if _task_scheduler_singleton is not _AUTOMATION_UNINITIALIZED:
        return _task_scheduler_singleton  # type: ignore[return-value]

    config = _load_automation_config()
    _task_scheduler_singleton = TaskScheduler(
        uow_factory=get_uow,
        executor=await get_task_executor(),
        config=config,
        change_bus=RedisTaskChangeBus(redis_client=get_redis()),
    )
    logger.info("TaskScheduler singleton initialized")
    return _task_scheduler_singleton  # type: ignore[return-value]


async def get_automation_service() -> AutomationService:
    """获取自动化任务应用服务(每次调用创建新实例, 但持有单例scheduler/executor)"""
    config = _load_automation_config()
    return AutomationService(
        uow_factory=get_uow,
        scheduler=await get_task_scheduler(),
        executor=await get_task_executor(),
        config=config,
        semantic_filter=await get_webhook_semantic_filter(config),
        routine_service_provider=get_routine_service,
        session_wake_service_provider=get_session_wake_service,
    )


async def _publish_mcp_event(server_name: str, method: str, payload: Dict[str, Any]) -> Any:
    """MCP常驻订阅的事件出口: 交给自动化服务按任务过滤/去重/触发"""
    service = await get_automation_service()
    return await service.trigger_mcp_event(server_name, method, payload)


_MCP_EVENT_SUBSCRIBER_UNINITIALIZED = object()
_mcp_event_subscriber_singleton: Optional["MCPEventSubscriber"] = _MCP_EVENT_SUBSCRIBER_UNINITIALIZED  # type: ignore[assignment]


async def get_mcp_event_subscriber() -> "MCPEventSubscriber":
    """获取MCP事件常驻订阅器单例(进程级, 惰性初始化, lifespan启停)

    仅为存在启用mcp_event任务的MCP服务建立长连接;多副本各自订阅,
    重复触发出trigger_mcp_event的Redis去重键拦截。
    """
    global _mcp_event_subscriber_singleton
    if _mcp_event_subscriber_singleton is not _MCP_EVENT_SUBSCRIBER_UNINITIALIZED:
        return _mcp_event_subscriber_singleton  # type: ignore[return-value]

    from app.application.automation.events.mcp_subscriber import MCPEventSubscriber

    _mcp_event_subscriber_singleton = MCPEventSubscriber(
        uow_factory=get_uow,
        config=_load_automation_config(),
        mcp_config_loader=_load_mcp_config_from_db,
        event_publisher=_publish_mcp_event,
    )
    logger.info("MCP event subscriber singleton initialized")
    return _mcp_event_subscriber_singleton  # type: ignore[return-value]


# ==================== webhook二级语义过滤(Q4-C, 惰性单例) ====================
# LLM客户端无状态(httpx包装),构建一次进程级复用;配置签名变化时按需重建
_SEMANTIC_FILTER_UNINITIALIZED = object()
_semantic_filter_singleton: Optional[object] = _SEMANTIC_FILTER_UNINITIALIZED  # type: ignore[assignment]
_semantic_filter_signature: Optional[str] = None


async def get_webhook_semantic_filter(config: "AutomationConfig"):
    """获取webhook语义过滤器(配置开启时构建fast档LLM判定器,否则None零开销)

    LLM档位从模型目录解析(fast→planner→main),目录无可用模型返回None
    (开关虽开但无可用LLM,过滤器恒放行)。

    Args:
        config: 配置对象
    """
    global _semantic_filter_singleton, _semantic_filter_signature
    from app.domain.automation.webhook_semantic_filter import WebhookSemanticFilter

    if not getattr(config, "webhook_semantic_filter_enabled", False):
        return None
    chain = await resolve_lightweight_llm_chain()
    signature = f"{get_file_app_config_repository().signature()}|{id(chain)}|filter"
    if (
        _semantic_filter_singleton is not _SEMANTIC_FILTER_UNINITIALIZED
        and signature == _semantic_filter_signature
    ):
        return _semantic_filter_singleton  # type: ignore[return-value]

    llm = chain[0] if chain else None
    _semantic_filter_singleton = WebhookSemanticFilter(llm=llm)
    _semantic_filter_signature = signature
    if llm is not None:
        logger.info("Webhook secondary semantic filter enabled (fast-tier LLM judging)")
    else:
        logger.warning("Webhook semantic filtering enabled but no LLM tier available (always allow)")
    return _semantic_filter_singleton


# ==================== 例程服务(Q5, 惰性单例) ====================
_ROUTINE_SERVICE_UNINITIALIZED = object()
_routine_service_singleton: Optional[object] = _ROUTINE_SERVICE_UNINITIALIZED  # type: ignore[assignment]
_routine_service_signature: Optional[str] = None


async def get_routine_service():
    """获取例程应用服务单例(蒸馏LLM档位链随模型目录重建,解析失败降级原文模板)"""
    global _routine_service_singleton, _routine_service_signature
    from app.application.automation.routines.service import RoutineService

    try:
        llm_chain = await resolve_lightweight_llm_chain()
    except Exception as e:
        logger.warning(f"Routine distillation LLM resolution failed (falling back to original template): {e}")
        llm_chain = []
    # 档位链缓存 30s, 链接构变化(模型目录更新)时同步重建服务
    signature = f"{get_file_app_config_repository().signature()}|{id(llm_chain)}|routine"
    if (
        _routine_service_singleton is not _ROUTINE_SERVICE_UNINITIALIZED
        and signature == _routine_service_signature
    ):
        return _routine_service_singleton  # type: ignore[return-value]
    _routine_service_singleton = RoutineService(
        uow_factory=get_uow,
        llm=llm_chain[0] if llm_chain else None,
        fallback_llms=llm_chain[1:],
    )
    _routine_service_signature = signature
    logger.info(f"RoutineService singleton created (Q5 routine distillation + trigger rendering, distillation tier chain={len(llm_chain)})")
    return _routine_service_singleton