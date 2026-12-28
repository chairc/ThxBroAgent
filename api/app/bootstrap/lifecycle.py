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

"""进程生命周期编排：启动/关闭钩子的唯一入口。

`main.py` 只创建应用并把 lifespan 委托给本模块；这里集中所有资源的
初始化与释放顺序（Redis/Postgres/COS、种子数据、沙箱池、调度器、订阅器等）。

迁移自 app/main.py（202611-api-business-layout T2），启动顺序与失败降级语义逐条保持。
"""
import asyncio
import logging
import os
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from alembic import command
from alembic.config import Config
from fastapi import FastAPI

from app.bootstrap.wiring.agents import (
    get_agent_service,
    get_sandbox_ttl_manager,
    init_sandbox_pool,
    reclaim_orphan_pool_sandboxes,
    shutdown_sandbox_pool,
    start_sandbox_ttl_reconcile,
    stop_sandbox_ttl_reconcile,
)
from app.bootstrap.wiring.automation import get_mcp_event_subscriber, get_task_scheduler
from app.bootstrap.wiring.a2a import get_a2a_inbound_service
from app.bootstrap.wiring.files import shutdown_file_sync_worker, start_file_sync_worker
from app.bootstrap.wiring.identity import (
    start_account_cleanup_worker,
    stop_account_cleanup_worker,
)
from app.bootstrap.wiring.queue import shutdown_queued_execution, start_queued_execution
from app.bootstrap.wiring.models import start_model_health_probe, stop_model_health_probe
from app.bootstrap.wiring.skills import get_skill_service
from app.core.config import get_settings
from app.domain.skills.cache.prompt_cache import SkillsPromptCache
from app.infrastructure.logging import setup_logging
from app.infrastructure.storage.postgres import get_postgres, get_uow
from app.infrastructure.storage.pubsub_pool import get_session_pubsub_pool
from app.infrastructure.storage.redis import get_redis

settings = get_settings()
logger = logging.getLogger(__name__)


async def _seed_mcp_a2a_config() -> None:
    """MCP/A2A配置种子化到数据库(幂等)

    架构决策: 运行时配置全部走DB,config.yaml不再存储MCP/A2A配置。
    全新部署时从内嵌种子常量播种;已有部署跳过(保留管理员通过UI做的修改)。
    同时对工具白名单字段(cacheable_tools/idempotent_tools)按字段独立幂等backfill
    (仅当所有server的该字段为空时执行,保护管理员通过UI做的修改)。
    """
    from app.domain.app_config.models.app_config import MCPServerConfig, MCPTransport

    # 内嵌种子: 全新部署时播种的MCP服务配置(含工具白名单)
    _SEED_MCP_SERVERS: dict[str, dict] = {}

    # 高德地图key属环境凭证,从环境变量注入;未配置时跳过种子,由管理员在UI中按需添加
    amap_key = (settings.amap_mcp_key or "").strip()
    if amap_key:
        _SEED_MCP_SERVERS["amap"] = {
            "transport": MCPTransport.STREAMABLE_HTTP,
            "enabled": True,
            "description": "高德地图MCP服务，提供天气查询、地图导航、位置识别、路线规划等能力",
            "url": f"https://mcp.amap.com/mcp?key={amap_key}",
            "category": "system",
            "cacheable_tools": ["maps_weather", "maps_geo", "maps_direction"],
        }
    else:
        logger.warning("AMAP_MCP_KEY not configured, skipping AMap MCP service seeding")

    # 需幂等backfill的per-server工具白名单字段
    _TOOL_WHITELIST_FIELDS = ("cacheable_tools", "idempotent_tools")

    try:
        async with get_uow() as uow:
            # 1.MCP配置种子化(全新DB时执行;用户自建配置不参与全局种子判定)
            existing_mcp = await uow.mcp_server.get_global_as_config()
            if existing_mcp.mcpServers:
                logger.debug("MCP config already exists in DB, skipping seeding")
            else:
                for name, cfg_data in _SEED_MCP_SERVERS.items():
                    server_config = MCPServerConfig(**cfg_data)
                    await uow.mcp_server.save(server_config, name)
                logger.info(f"MCP config seeding completed: {len(_SEED_MCP_SERVERS)} services")

            # 2.工具白名单幂等backfill(按字段独立,所有server的该字段为空时执行)
            # 使用get_all_named获取含服务名的列表(MCPServerConfig无name属性)
            existing_named = await uow.mcp_server.get_all_named()
            for field in _TOOL_WHITELIST_FIELDS:
                if not existing_named:
                    break
                if any(getattr(cfg, field, None) or [] for _, cfg in existing_named):
                    continue  # 任一server已配置则跳过,保护UI修改
                backfilled = 0
                for name, cfg in existing_named:
                    seed = _SEED_MCP_SERVERS.get(name)
                    seed_tools = seed.get(field) if seed else None
                    if seed_tools:
                        setattr(cfg, field, list(seed_tools))
                        await uow.mcp_server.save(cfg, name)
                        backfilled += 1
                if backfilled > 0:
                    logger.info(f"{field} backfill completed: {backfilled} MCP services")

            # 3.A2A配置种子化(当前无A2A服务,保留逻辑供未来扩展)
            existing_a2a = await uow.a2a_server.get_global_as_config()
            if not existing_a2a.a2a_servers:
                logger.debug("No A2A config needs seeding")
    except Exception as e:
        logger.error(f"MCP/A2A config seeding failed (non-blocking): {str(e)}")


async def _bootstrap_foundation() -> None:
    """初始化日志、迁移、基础客户端、配置种子与提示词缓存"""
    # 0.重新初始化日志系统(uvicorn启动时dictConfig会影响根日志处理器，需要在此重新配置)
    setup_logging()

    # 1.日志打印代码已经开始执行了
    logger.info("API service initializing")

    # 2.运行数据库迁移(将数据同步到生产环境)
    # Compose部署由api-migrate服务在API启动前统一执行,避免每个API副本重复迁移;
    # 仅本地直接运行API(非Compose)时通过 RUN_DB_MIGRATION_ON_STARTUP=true 开启。
    # 可观测性: alembic.env会调用fileConfig(alembic.ini)重新配置根logger,
    # 其中[logger_root] level=WARNING 会覆盖 setup_logging() 的 DEBUG/INFO 级别,
    # 导致后续应用子logger(如agent_task_runner/metrics_collector)的INFO日志被过滤,
    # 指标快照等可观测性输出无法被ELK采集。迁移完成后必须重新初始化日志系统。
    if settings.run_db_migration_on_startup:
        alembic_cfg = Config("alembic.ini")
        command.upgrade(alembic_cfg, "head")
        setup_logging()  # 重新初始化日志系统,恢复 INFO/DEBUG 级别,保障可观测性

    # 3.初始化Redis/Postgres/Cos客户端
    await get_redis().init()

    # 初始化 BotRunRegistry（注入 Redis 供应商，领域层不直接依赖基础设施）
    from app.domain.bots.runtime.run_registry import init_bot_run_registry
    init_bot_run_registry(redis_supplier=get_redis)
    await get_postgres().init()

    # MCP/A2A配置种子化(从内嵌常量播种到DB,仅首次启动执行)
    await _seed_mcp_a2a_config()

    # 加载系统设置覆盖层(DB > config.yaml > 代码默认值), 失败不阻断主流程
    try:
        from app.core.system_settings import refresh_system_settings_overlay
        await refresh_system_settings_overlay(force=True)
    except Exception as e:
        logger.warning(f"System settings load failed (using config.yaml defaults): {str(e)}")

    # 4.初始化Skills提示词缓存
    try:
        skill_service = get_skill_service()
        await SkillsPromptCache.initialize(skill_service)
    except Exception as e:
        logger.warning(f"Skills prompt cache initialization failed (non-blocking): {str(e)}")


async def _initialize_sandbox_runtime() -> None:
    """初始化沙箱预热池、孤儿清理、TTL 消费与文件同步后台（均失败降级）"""
    # 回收无主的空闲沙箱容器(预热池泄漏兜底,须在池初始化之前执行:
    # 先清理上一代进程遗留的超龄running池成员,再让本进程创建新的池成员)
    try:
        await reclaim_orphan_pool_sandboxes()
    except Exception as e:
        logger.warning(f"Orphan pool sandbox reclamation failed (non-blocking): {str(e)}")

    # 初始化沙箱预热池(配置启用时预创建待命沙箱,失败不阻断主流程)
    try:
        await init_sandbox_pool()
    except Exception as e:
        logger.warning(f"Sandbox pool initialization failed (non-blocking): {str(e)}")

    # 启动时清理孤儿沙箱容器(防止API重启后TTL任务丢失导致沙箱累积)
    # 清理paused(休眠残留)+exited/dead/removing状态沙箱,不清理running(预热池/活跃会话)
    # 用asyncio.to_thread包装同步Docker SDK调用,避免阻塞事件循环
    try:
        from app.infrastructure.external.sandbox.sandbox_cleanup import SandboxContainerCleaner
        cleaner = SandboxContainerCleaner.from_settings()
        cleanup_result = await asyncio.to_thread(cleaner.cleanup)
        if cleanup_result.cleaned_count > 0:
            logger.info(
                f"Startup orphan sandbox cleanup: {cleanup_result.cleaned_count} cleaned, "
                f"{len(cleanup_result.skipped)} skipped, {len(cleanup_result.failed)} failed"
            )
    except Exception as e:
        logger.warning(f"Startup orphan sandbox cleanup failed (non-blocking): {str(e)}")

    # 启动分布式TTL消费循环(轮询Redis Sorted Set消费过期休眠/销毁任务)
    # 失败不阻断主流程: TTL消费循环异常时沙箱仍可由单机asyncio.Task兜底(若ttl_manager=None)
    try:
        agent_service = await get_agent_service()
        ttl_manager = get_sandbox_ttl_manager()
        await ttl_manager.start_consumer(
            hibernate_callback=agent_service._hibernate_session_sandbox,
            destroy_callback=agent_service._destroy_session_sandbox,
        )
    except Exception as e:
        logger.warning(f"Distributed TTL consumer loop start failed (non-blocking): {str(e)}")

    # 启动沙箱TTL泄漏对账循环(兜底: 容器在跑但两个TTL队列都无记录的会话重新登记)
    try:
        await start_sandbox_ttl_reconcile()
    except Exception as e:
        logger.warning(f"Sandbox TTL reconcile loop start failed (non-blocking): {str(e)}")

    # 启动文件同步后台Worker(P1文件交付链路优化: Reconciler对账循环+熔断器)
    # 失败不阻断主流程: Worker异常时Runner降级同步上传路径
    try:
        start_file_sync_worker()
    except Exception as e:
        logger.warning(f"File sync worker start failed (non-blocking, Runner falls back to sync path): {e}")


async def _start_background_workers() -> None:
    """启动调度器/事件订阅/僵尸会话恢复/排队派发/账号清理/健康巡检/A2A恢复（均失败降级）"""
    # 5.启动定时任务调度器(从DB reconcile全部enabled任务, 失败仅降级不阻断)
    try:
        scheduler = await get_task_scheduler()
        await scheduler.start()
    except Exception as e:
        logger.error(f"Scheduled task scheduler start failed (non-blocking): {str(e)}")

    # 5.1启动MCP事件常驻订阅器(Q4 mcp_event: 仅为存在启用事件任务的MCP服务建长连接)
    try:
        subscriber = await get_mcp_event_subscriber()
        await subscriber.start()
    except Exception as e:
        logger.error(f"MCP event subscriber start failed (non-blocking): {str(e)}")

    # 启动僵尸会话恢复(定时检测RUNNING/PENDING超时会话,防止后台任务异常终止后僵尸会话)
    try:
        agent_service = await get_agent_service()
        await agent_service.start_zombie_recovery()
    except Exception as e:
        logger.warning(f"Zombie session recovery start failed (non-blocking): {str(e)}")

    # P1-3 排队执行: 启动本进程派发循环(开关关闭时无任何副作用)
    try:
        await start_queued_execution()
    except Exception as e:
        logger.warning(f"Queued dispatch loop start failed (non-blocking): {str(e)}")

    # 账号注销到期清理: 数据库到期记录 + 多副本原子领取, 失败不阻断主流程
    try:
        await start_account_cleanup_worker()
    except Exception as e:
        logger.warning(f"Account cleanup worker start failed (non-blocking): {str(e)}")

    # 模型健康巡检: 15 分钟一轮, Redis SET NX 多副本去重, 开关关闭时零副作用
    try:
        await start_model_health_probe()
    except Exception as e:
        logger.warning(f"Model health probe start failed (non-blocking): {str(e)}")

    # U5 A2A 入站恢复: 超龄活跃任务置失败 + 过期终态任务清理
    # 开关关闭时也安全(仅做数据清理,不暴露任何入站接口)
    try:
        inbound_service = await get_a2a_inbound_service()
        await inbound_service.startup_recovery()
    except Exception as e:
        logger.warning(f"A2A inbound startup recovery failed (non-blocking): {str(e)}")


async def _stop_background_workers() -> None:
    """按启动逆序停止后台工作器（单步失败不阻断后续关闭）"""
    # 停止到期清理任务(未处理账户保留冻结与租约, 由其他副本或下次启动继续)
    try:
        await stop_account_cleanup_worker()
    except Exception as e:
        logger.warning(f"Account cleanup worker shutdown failed (non-blocking): {str(e)}")

    # 停止模型健康巡检循环(未完成的巡检由下次启动继续)
    try:
        await stop_model_health_probe()
    except Exception as e:
        logger.warning(f"Model health probe shutdown failed (non-blocking): {str(e)}")

    # 停止排队派发循环(未完成的排队行保留 running, 交由其他副本回收)
    try:
        await shutdown_queued_execution()
    except Exception as e:
        logger.warning(f"Queued dispatch loop shutdown failed (non-blocking): {str(e)}")

    # 7.关闭MCP事件常驻订阅器(断开长连接,停止事件分发)
    try:
        subscriber = await get_mcp_event_subscriber()
        await subscriber.stop()
    except Exception as e:
        logger.warning(f"MCP event subscriber shutdown failed (non-blocking): {str(e)}")

    # 7.1关闭定时任务调度器(不打断在跑执行)
    try:
        scheduler = await get_task_scheduler()
        await scheduler.shutdown()
    except Exception as e:
        logger.warning(f"Scheduled task scheduler shutdown failed (non-blocking): {str(e)}")


async def _shutdown_runtime_services() -> None:
    """停止沙箱/同步/订阅运行时、关闭 Agent 与基础客户端"""
    # 停止分布式TTL消费循环(取消后台轮询Task)
    try:
        await get_sandbox_ttl_manager().stop_consumer()
    except Exception as e:
        logger.warning(f"Distributed TTL consumer loop shutdown failed (non-blocking): {e}")

    # 停止沙箱TTL泄漏对账循环
    try:
        await stop_sandbox_ttl_reconcile()
    except Exception as e:
        logger.warning(f"Sandbox TTL reconcile loop shutdown failed (non-blocking): {e}")

    # 停止文件同步后台Worker(取消Reconciler对账循环)
    try:
        await shutdown_file_sync_worker()
    except Exception as e:
        logger.warning(f"File sync worker shutdown failed (non-blocking): {e}")

    # 关闭沙箱预热池(销毁所有待命沙箱)
    try:
        await shutdown_sandbox_pool()
    except Exception as e:
        logger.warning(f"Sandbox pool shutdown failed (non-blocking): {e}")

    # 停止会话订阅多路复用池(T1.1: 关闭专用pubsub连接与读循环)
    try:
        await get_session_pubsub_pool().shutdown()
    except Exception as e:
        logger.warning(f"Session subscription multiplex pool shutdown failed (non-blocking): {e}")

    try:
        # 8.等待agent服务关闭
        logger.info("Agent service shutting down")
        agent_service = await get_agent_service()
        await asyncio.wait_for(agent_service.shutdown(), timeout=30.0)
        logger.info("Agent service shut down successfully")
    except asyncio.TimeoutError:
        logger.warning("Agent service shutdown timed out, forcing shutdown; some tasks will be released")
    except Exception as e:
        logger.error(f"Error during agent service shutdown: {str(e)}")

    # 6.关闭其他应用
    await get_redis().shutdown()
    await get_postgres().shutdown()

    # T4.1: 标记本worker进程已退出(清理multiproc指标残留,防止livesum虚高)
    try:
        if os.environ.get("PROMETHEUS_MULTIPROC_DIR"):
            from prometheus_client import multiprocess as _mp
            _mp.mark_process_dead(os.getpid())
    except Exception:
        pass

    logger.info("API service shut down successfully")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """创建FastAPI应用生命周期上下文管理器

    Args:
        app: 应用
    """
    await _bootstrap_foundation()
    await _initialize_sandbox_runtime()
    await _start_background_workers()
    try:
        # 6.lifespan分界点
        yield
    finally:
        await _stop_background_workers()
        await _shutdown_runtime_services()
