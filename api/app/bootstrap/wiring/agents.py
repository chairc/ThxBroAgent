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

"""Agent 执行面装配：LLM/搜索/缓存/沙箱池/分布式锁/TTL 与 AgentService 单例。

组合根（bootstrap）职责：只负责对象构造与生命周期编排，不含业务规则。
迁移自 app/interfaces/service_dependencies.py（202611-api-business-layout T2）。
"""
import asyncio
import logging
from typing import Optional

from app.application.agents.service import AgentService
from app.application.identity.token.service import get_mcp_service_token_service
from app.bootstrap.wiring.config import (
    _build_search_stack,
    get_file_app_config_repository,
    get_prompt_cache,
)
from app.bootstrap.wiring.files import get_file_sync_worker
from app.bootstrap.wiring.knowledge import get_knowledge_service
from app.bootstrap.wiring.models import get_model_usage_service, resolve_deployment_models
from app.bootstrap.wiring.subscription import get_credit_service
from app.bootstrap.wiring.skills import get_skill_service
from app.core.config import get_settings
from app.core.features import is_session_lock_hardened
from app.domain.app_config.models.app_config import A2AConfig, MCPConfig
from app.infrastructure.external.file_storage.factory import get_file_storage
from app.infrastructure.external.json_parser.repair_json_parser import RepairJSONParser
from app.infrastructure.external.sandbox.docker_sandbox import DockerSandbox
from app.infrastructure.external.sandbox.sandbox_pool import SandboxPool
from app.infrastructure.external.task.redis_stream_task import RedisStreamTask
from app.infrastructure.storage.idempotent_tool_registry import IdempotentToolRegistry
from app.infrastructure.storage.search_cache import SearchCache
from app.infrastructure.storage.tool_cache import ToolResultCache
from app.infrastructure.storage.distributed_lock import RedisSessionLock
from app.infrastructure.storage.postgres import get_uow
from app.infrastructure.storage.redis import get_redis
from app.infrastructure.storage.sandbox_ttl_manager import SandboxTtlManager

logger = logging.getLogger(__name__)
settings = get_settings()


async def _get_user_mcp_api_key(user_id: str, server_name: str) -> Optional[str]:
    """用户个人MCP API Key获取函数(B模式: user_api_key策略MCP凭证注入)

    从DB读取管理员为该用户在该服务配置的个人密钥;未配置/DB异常返回None,
    MCPTool降级为无认证调用(由业务系统401触发自愈/任务暂停)。
    """
    if not user_id or not server_name:
        return None
    try:
        async with get_uow() as uow:
            return await uow.permission.get_user_mcp_api_key(user_id, server_name)
    except Exception as e:
        logger.warning(f"Failed to get user MCP API key (user_id={user_id}, server={server_name}): {e}")
        return None


async def _load_mcp_config_from_db() -> MCPConfig:
    """从DB加载全局MCP配置(owner为空,DB不可用时抛异常不降级)

    用户自建配置含个人凭证且仅本人可用,不进入进程级默认配置/白名单聚合。
    """
    async with get_uow() as uow:
        return await uow.mcp_server.get_global_as_config()


async def _load_a2a_config_from_db() -> A2AConfig:
    """从DB加载全局A2A配置(owner为空,DB不可用时抛异常不降级)"""
    async with get_uow() as uow:
        return await uow.a2a_server.get_global_as_config()


async def _aggregate_mcp_tools_from_db(attr: str) -> list:
    """从DB聚合per-server工具白名单(bare tool name → 完整名)

    通用聚合逻辑: 遍历所有MCP server的指定白名单字段(cacheable_tools/idempotent_tools),
    聚合为 mcp_{server_name}_{tool_name} 完整名列表供运行时匹配。
    """
    mcp_config = await _load_mcp_config_from_db()
    aggregated: list[str] = []
    for server_name, cfg in mcp_config.mcpServers.items():
        for tool_name in (getattr(cfg, attr, None) or []):
            aggregated.append(f"mcp_{server_name}_{tool_name}")
    return aggregated


async def _load_cacheable_mcp_tools_from_db() -> list:
    """从DB聚合cacheable_mcp_tools(供ToolResultCache匹配)"""
    return await _aggregate_mcp_tools_from_db("cacheable_tools")


async def _load_idempotent_mcp_tools_from_db() -> list:
    """从DB聚合幂等去重MCP工具白名单(供IdempotentToolRegistry匹配)"""
    return await _aggregate_mcp_tools_from_db("idempotent_tools")



# ==================== AgentService单例管理 ====================
# AgentService为进程级单例, 在lifespan中惰性初始化。
# 持有LLM/MCP/A2A/缓存等重资源实例, 避免每次请求重建(含3次DB查询)。
# 配置签名热更新: 每次获取时比对config.yaml内容签名(SHA-256),
# 管理端更新LLM配置(如更换api_key)后,新会话立即使用新配置,无需重启进程。
# 注: 多副本部署依赖Nginx ip_hash会话粘性,配置保存与后续请求路由到同一副本。
_AGENT_SERVICE_UNINITIALIZED = object()
_agent_service_singleton: Optional[AgentService] = _AGENT_SERVICE_UNINITIALIZED  # type: ignore[assignment]
_agent_service_config_signature: Optional[str] = None  # 单例构建时的配置文件签名
_agent_service_degraded: bool = False  # 单例是否在无官方部署模型下降级构建
_agent_service_rebuild_lock = asyncio.Lock()  # 防止并发请求触发重复重建


async def _current_config_signature() -> str:
    """组合配置签名: config.yaml内容签名 + MCP版本号 + 系统设置版本号

    - YAML签名: 管理端保存 Agent/搜索等非模型配置或手动编辑文件后变化;
      模型目录变更不进入签名(部署级模型由 resolve_deployment_models 的 30s 缓存刷新,
      主对话按每轮解析实时生效);
    - MCP版本号: 管理端变更MCP服务(含cacheable/idempotent白名单)后INCR,
      弥补DB白名单不经过config.yaml、签名无法感知的盲区(会话2e836493根因);
    - 系统设置版本号: 超管修改DB覆盖项(品牌名/侧边栏/agent_config等)后INCR,
      同时在此处按版本号增量刷新进程内覆盖快照, 保证DB > config.yaml 立即生效。
    Redis异常时版本号返回空串,签名退化为仅YAML(不阻塞主流程)。
    """
    from app.core.system_settings import refresh_system_settings_overlay

    settings_version = await refresh_system_settings_overlay()
    yaml_signature = get_file_app_config_repository().signature()
    from app.infrastructure.storage.mcp_runtime_version import get_mcp_runtime_version
    mcp_version = await get_mcp_runtime_version()
    return f"{yaml_signature}|mcpv={mcp_version}|sv={settings_version}"


async def _build_agent_service() -> AgentService:
    """从配置仓库与模型目录加载配置,构建全新的AgentService实例(不含单例缓存逻辑)"""
    # 1.获取应用配置信息(Agent/Search等非模型配置仍从YAML读取)
    app_config_repository = get_file_app_config_repository()
    app_config = app_config_repository.load()

    # 1.1 MCP/A2A配置从DB加载(运行时配置统一走DB,不降级)
    mcp_config = await _load_mcp_config_from_db()
    a2a_config = await _load_a2a_config_from_db()

    # 2.部署级模型从模型目录解析(主/规划/轻快/视觉兜底);无官方模型时仍构建服务,
    # 主对话按每轮模型解析使用用户个人模型, 规划/轻量档位与搜索栈按既有降级语义处理。
    deployment = await resolve_deployment_models()
    if deployment is None:
        llm = None
        planner_llm = None
        multimodal_llm = None
        fast_llm = None
        token_counter = None
        context_window = 64000
        main_config = None
        logger.info(
            "No official model configured; AgentService starts without deployment LLM "
            "(chat uses per-turn personal model resolution)"
        )
    else:
        llm = deployment.main_llm
        planner_llm = deployment.planner_llm  # PlanAgent轻量化: 未单独配置时降级主模型
        multimodal_llm = deployment.multimodal_llm  # 浏览器visual_click视觉兜底,None时降级不可用
        fast_llm = deployment.fast_llm  # E1快慢分级: 未配置独立档时由主模型派生(关闭思考/低强度)
        if planner_llm is not None:
            logger.info("PlannerAgent uses a dedicated deployment model")
        if multimodal_llm is not None:
            logger.info("Browser vision fallback model resolved from the model catalog")
        if fast_llm is not None:
            logger.info("Light tasks use the fast tier (dedicated or derived from main model)")
        token_counter = deployment.token_counter
        context_window = deployment.context_window
        main_config = deployment.main_config
    # 消息级模型解析器与用量服务: 模型目录为唯一事实源, 常驻注入
    from app.application.app_config.catalog.model_resolver import TurnModelResolver

    turn_model_resolver = TurnModelResolver(uow_factory=get_uow)
    model_usage_service = get_model_usage_service()
    file_storage = get_file_storage()
    search_config = app_config.search_config
    search_engine, content_fetcher = _build_search_stack(app_config, main_config)
    search_cache = SearchCache(
        redis_client=get_redis(),
        ttl=search_config.cache_ttl_seconds,
        key_prefix=search_config.cache_key_prefix,
    ) if search_config.cache_enabled else None

    # 工具结果缓存(可选),仅缓存白名单中的幂等工具结果
    tool_cache_config = app_config.tool_cache_config
    # cacheable_mcp_tools从DB加载(per-server cacheable_tools聚合为完整名)
    cacheable_mcp_tools = await _load_cacheable_mcp_tools_from_db()
    tool_cache = ToolResultCache(
        redis_client=get_redis(),
        ttl=tool_cache_config.ttl_seconds,
        key_prefix=tool_cache_config.key_prefix,
        cacheable_tools=tool_cache_config.cacheable_tools,
        cacheable_mcp_tools=cacheable_mcp_tools,
    ) if tool_cache_config.enabled else None
    if tool_cache is not None:
        logger.info(
            f"Tool result cache enabled: ttl={tool_cache_config.ttl_seconds}s, "
            f"cacheable_tools={tool_cache_config.cacheable_tools}, "
            f"cacheable_mcp_tools(DB)={len(cacheable_mcp_tools)} items"
        )

    # 工具并行执行配置(默认关闭,启用后多工具调用并行化)
    tool_execution_config = app_config.tool_execution_config
    if tool_execution_config.enabled:
        logger.info(
            f"Parallel tool execution enabled: max_concurrency={tool_execution_config.max_concurrency}, "
            f"stateful_prefixes={tool_execution_config.stateful_tool_prefixes}"
        )

    # 幂等工具调用去重(通用型框架能力): 防止LLM在长会话中重复发起相同参数的幂等写操作
    idempotent_dedup_config = app_config.idempotent_tool_dedup_config
    # idempotent_mcp_tools从DB加载(per-server idempotent_tools聚合为完整名),
    # 与YAML白名单(降级fallback)合并去重
    idempotent_mcp_tools = await _load_idempotent_mcp_tools_from_db()
    dedup_tools = list(dict.fromkeys(
        idempotent_dedup_config.idempotent_tools + idempotent_mcp_tools
    ))
    idempotent_registry = IdempotentToolRegistry(
        redis_client=get_redis(),
        ttl=idempotent_dedup_config.ttl_seconds,
        key_prefix=idempotent_dedup_config.key_prefix,
        dedup_tools=dedup_tools,
    ) if idempotent_dedup_config.enabled else None
    if idempotent_registry is not None:
        logger.info(
            f"Idempotent tool call dedup enabled: ttl={idempotent_dedup_config.ttl_seconds}s, "
            f"idempotent_tools(yaml)={idempotent_dedup_config.idempotent_tools}, "
            f"idempotent_tools(DB)={len(idempotent_mcp_tools)} items"
        )

    # 会话级提示词缓存(可选,L1内存+L2 Redis): 持久化MCP/Skills/A2A提示词,降低token消耗
    # 单例复用: 与get_skill_service()共享同一实例,L1内存缓存跨组件复用
    prompt_cache = get_prompt_cache()

    # 沙箱预热池(可选): 配置启用时从单例获取,未启用时为None(降级为即时创建)
    sandbox_pool = get_sandbox_pool() if settings.sandbox_pool_enabled else None

    # 分布式会话锁(单例): Redis SET NX EX,支持多进程互斥
    redis_lock = get_redis_session_lock()

    # 分布式TTL管理器(单例): Redis Sorted Set,支持多实例共享+重启不丢失
    ttl_manager = get_sandbox_ttl_manager()

    # 3.实例Agent服务并返回
    # 惰性服务提供者: 会话唤醒/Worker 服务与本模块存在循环装配,按需在此导入函数引用
    from app.bootstrap.wiring.sessions import (
        get_session_wake_service,
        get_worker_session_service,
    )

    agent_service = AgentService(
        uow_factory=get_uow,
        llm=llm,
        planner_llm=planner_llm,  # PlanAgent轻量化: 规划Agent专用LLM(可选)
        multimodal_llm=multimodal_llm,  # 多模态LLM(可选): 浏览器visual_click视觉兜底
        agent_config=app_config.agent_config,
        mcp_config=mcp_config,
        a2a_config=a2a_config,
        fast_llm=fast_llm,  # E1快慢分级: 轻量任务快档LLM(意图分类/重排等;无独立档时派生)
        sandbox_cls=DockerSandbox,
        task_cls=RedisStreamTask,
        json_parser=RepairJSONParser(),
        search_engine=search_engine,
        content_fetcher=content_fetcher,
        search_cache=search_cache,
        deep_research_config=search_config.deep_research_config,
        file_storage=file_storage,
        skill_service=get_skill_service(),
        token_counter=token_counter,
        context_window=context_window,
        tool_cache=tool_cache,  # 工具结果缓存(可选)
        tool_execution_config=tool_execution_config,  # 工具并行执行配置
        idempotent_registry=idempotent_registry,  # 幂等工具调用去重注册表(可选)
        file_presentation_config=app_config.file_presentation_config,  # 文件展示策略配置(集中化交付物过滤)
        prompt_cache=prompt_cache,  # 会话级提示词缓存(MCP/Skills/A2A持久化)
        sandbox_pool=sandbox_pool,  # 沙箱预热池(可选)
        redis_lock=redis_lock,  # 分布式会话锁(可选,None时降级asyncio.Lock)
        ttl_manager=ttl_manager,  # 分布式TTL管理器(可选,None时降级asyncio.Task)
        user_api_key_provider=_get_user_mcp_api_key,  # B模式: 用户个人MCP Key获取函数(按user_id+server_name从DB读取,供MCP调用注入)
        service_token_provider=get_mcp_service_token_service().get_valid_token,  # 服务级令牌: service_account策略MCP凭证(按凭证缓存/临期刷新)
        file_sync_worker=get_file_sync_worker(),  # P1文件异步同步: 后台Worker单例
        knowledge_service=get_knowledge_service(),  # 知识库服务(用户无启用库时会话零注入)
        llm_config=main_config,  # U2: Bot 版本模型覆盖的派生基底
        worker_session_service_provider=get_worker_session_service,
        session_wake_service_provider=get_session_wake_service,
        turn_model_resolver=turn_model_resolver,  # 消息级模型选择(开关关闭时为None)
        model_usage_service=model_usage_service,  # 模型用量/配额(与解析器同开关)
        credit_service=get_credit_service(),  # 积分额度(预检/结算,默认关闭)
    )
    return agent_service


async def _can_reuse_agent_service(signature: str) -> bool:
    """单例可复用判定: 配置签名一致且未处于降级态

    降级单例(构建时无官方部署模型)在官方模型就绪后强制重建,
    以恢复部署级规划/轻量/视觉档位、Bot 模型覆盖基底与搜索栈密钥。

    Args:
        signature: 当前配置签名

    Returns:
        True 表示可直接复用现有单例
    """
    if _agent_service_singleton is _AGENT_SERVICE_UNINITIALIZED:
        return False
    if signature != _agent_service_config_signature:
        return False
    if _agent_service_degraded and await resolve_deployment_models() is not None:
        return False
    return True


async def get_agent_service() -> AgentService:
    """获取AgentService单例(进程级, 惰性初始化+配置签名热更新)

    首次调用时从DB加载MCP/A2A配置+cacheable_tools(3次DB查询)构建单例;
    后续调用比对config.yaml内容签名,签名变化(管理端保存LLM配置/手动编辑文件)时
    在锁保护下重建单例,新会话立即使用新配置(修复api_key更新后需重启进程的缺陷)。
    路由通过Depends(get_agent_service)引用, lifespan中预初始化。

    重建安全性: 进行中的会话持有旧实例引用继续运行不受影响;
    长生命周期的TaskExecutor通过set_agent_service同步刷新引用。
    """
    global _agent_service_singleton, _agent_service_config_signature, _agent_service_degraded
    signature = await _current_config_signature()

    # 快路径: 单例已存在且配置签名未变化,直接返回(每次仅一次轻量哈希计算)
    if await _can_reuse_agent_service(signature):
        return _agent_service_singleton  # type: ignore[return-value]

    async with _agent_service_rebuild_lock:
        # 双重检查: 等锁期间可能已被并发请求完成重建
        if await _can_reuse_agent_service(signature):
            return _agent_service_singleton  # type: ignore[return-value]

        previous = _agent_service_singleton
        # 构建失败时保持旧单例不变(异常向上传播由全局异常处理器兜底),不影响存量会话
        service = await _build_agent_service()
        _agent_service_singleton = service
        _agent_service_config_signature = signature
        _agent_service_degraded = getattr(service, "_llm", None) is None

        # P1-3: 开关开启时把排队执行服务注入(关闭时返回 None, 全链路保持现状)
        # 排队装配与 Agent 装配互为依赖, 这里用函数内导入打断循环导入
        try:
            from app.bootstrap.wiring.queue import get_queued_execution_service

            queued_service = await get_queued_execution_service()
            if queued_service is not None:
                service.set_queued_execution(queued_service)
        except Exception as exc:
            logger.warning(f"Queued execution service injection failed (queueing disabled as fallback): {exc}")

        # 长生命周期单例(TaskExecutor)同步刷新AgentService引用,避免自动化任务使用过期LLM
        # 自动化装配依赖 Agent 装配, 这里同样用函数内导入打断循环导入
        from app.bootstrap.wiring import automation as _automation_wiring

        if (
            previous is not _AGENT_SERVICE_UNINITIALIZED
            and _automation_wiring._task_executor_singleton
            is not _automation_wiring._AUTOMATION_UNINITIALIZED
            and _automation_wiring._task_executor_singleton is not None
        ):
            _automation_wiring._task_executor_singleton.set_agent_service(service)

        if previous is not _AGENT_SERVICE_UNINITIALIZED:
            logger.info("App config change detected, AgentService singleton hot-rebuilt (effective for new sessions)")
        else:
            logger.info("AgentService singleton initialized (MCP/A2A config loaded from DB)")
        return service


# ==================== 沙箱预热池(单例管理) ====================
# SandboxPool为进程级单例, 在lifespan中initialize/shutdown。
# 配置未启用时get_sandbox_pool()返回None, AgentService降级为即时创建。
_SANDBOX_POOL_UNINITIALIZED = object()
_sandbox_pool_singleton: Optional[SandboxPool] = _SANDBOX_POOL_UNINITIALIZED  # type: ignore[assignment]


def get_sandbox_pool() -> Optional[SandboxPool]:
    """获取沙箱预热池单例(进程级, 惰性初始化)

    在lifespan中调用initialize()预创建沙箱,shutdown()清理待命沙箱。
    AgentService通过此单例获取预热沙箱,消除冷启动延迟。
    """
    global _sandbox_pool_singleton
    if _sandbox_pool_singleton is not _SANDBOX_POOL_UNINITIALIZED:
        return _sandbox_pool_singleton

    if not settings.sandbox_pool_enabled:
        _sandbox_pool_singleton = None
        return None

    _sandbox_pool_singleton = SandboxPool(
        sandbox_factory=DockerSandbox.create,
        min_size=settings.sandbox_pool_min_size,
        max_size=settings.sandbox_pool_max_size,
        max_idle_seconds=settings.sandbox_pool_max_idle_seconds,
    )
    logger.info(
        f"SandboxPool singleton created: min={settings.sandbox_pool_min_size}, "
        f"max={settings.sandbox_pool_max_size}"
    )
    return _sandbox_pool_singleton


async def init_sandbox_pool() -> None:
    """在应用lifespan中初始化沙箱预热池(预创建待命沙箱+技能脚本预同步)"""
    pool = get_sandbox_pool()
    if pool is not None:
        pool.set_prewarm_hook(_build_skill_prewarm_hook())
        await pool.initialize()


def _build_skill_prewarm_hook():
    """构造沙箱入池前技能脚本预同步钩子(首响应优化)

    预热池新沙箱入池前完成技能脚本全量同步, 会话首任务领取即就绪
    (此前首任务在启动关键路径全量上传, 实测13.5s)。
    """
    from app.domain.skills.services.script_sync import sync_skill_scripts

    skill_service = get_skill_service()
    allowlist = get_file_app_config_repository().load().agent_config.sandbox_skill_scripts_allowlist

    async def _hook(sandbox) -> None:
        await sync_skill_scripts(sandbox, skill_service, allowlist)

    return _hook


async def shutdown_sandbox_pool() -> None:
    """在应用lifespan关闭时清理预热池(销毁所有待命沙箱)"""
    global _sandbox_pool_singleton
    pool = _sandbox_pool_singleton
    if pool is not None and pool is not _SANDBOX_POOL_UNINITIALIZED:
        await pool.shutdown()
    _sandbox_pool_singleton = _SANDBOX_POOL_UNINITIALIZED


async def reclaim_orphan_pool_sandboxes() -> None:
    """启动时回收无主的空闲沙箱容器(预热池泄漏兜底)

    背景: 池成员在进程被强杀(SIGKILL)或关闭竞态下会失去属主,容器状态仍是running,
    既不被 SandboxContainerCleaner 清理(其状态白名单刻意排除running),
    也不在沙箱TTL队列中(TTL只管会话沙箱)→ 永久占用内存。

    删除条件(必须同时满足):
    1.名称匹配 sandbox-{8位hex} + 状态running + 创建时长 ≥ 阈值。
       阈值取 max(配置值, 3×max_idle): 池成员存活上限≈1.5×max_idle
       (max_idle空闲阈值 + 0.5×max_idle回收周期 + 创建耗时),取3倍留出
       抗事件循环饥饿的余量,因此不会误删其他worker/副本正在待命的池成员。
    2.无任何会话引用(含已完成会话的2小时续接复用窗口)。
       有引用者归 SandboxTtlManager 管辖,删除会破坏会话续接与沙箱内状态。

    保守策略: 会话引用查询失败时跳过该容器(宁可少清不可误删);任何异常不阻断启动。
    """
    from app.infrastructure.external.sandbox.sandbox_cleanup import SandboxContainerCleaner

    min_age = max(
        settings.sandbox_pool_orphan_min_age_seconds,
        3 * settings.sandbox_pool_max_idle_seconds,
    )
    cleaner = SandboxContainerCleaner.from_settings()
    candidates = await asyncio.to_thread(cleaner.list_aged_running_sandboxes, min_age)
    if not candidates:
        return

    reclaimed = 0
    for info in candidates:
        try:
            async with get_uow() as uow:
                referenced = await uow.session.exists_by_sandbox_id(info.name)
        except Exception as e:
            logger.warning(f"Sandbox [{info.name}] session reference lookup failed, skipping reclamation conservatively: {e}")
            continue
        if referenced:
            continue
        if await asyncio.to_thread(cleaner.force_remove, info.name):
            reclaimed += 1

    if reclaimed:
        logger.info(
            f"Startup orphan pool sandbox reclamation: {reclaimed} cleaned "
            f"({len(candidates)} candidates, age threshold {min_age}s)"
        )



# ==================== 分布式会话锁+TTL管理器(单例管理) ====================
# RedisSessionLock/SandboxTtlManager为进程级单例, 持有同一RedisClient连接。
# AgentService/TaskExecutor共用同一锁实例, 确保多组件间会话互斥一致。
_REDIS_LOCK_UNINITIALIZED = object()
_redis_lock_singleton: Optional[RedisSessionLock] = _REDIS_LOCK_UNINITIALIZED  # type: ignore[assignment]
# 关闭态沿用改动前的TTL常量, 保证与既有行为逐字节一致(不随配置漂移)
_SESSION_LOCK_LEGACY_TTL = 300

_TTL_MANAGER_UNINITIALIZED = object()
_ttl_manager_singleton: Optional[SandboxTtlManager] = _TTL_MANAGER_UNINITIALIZED  # type: ignore[assignment]


def get_redis_session_lock() -> RedisSessionLock:
    """获取分布式会话锁单例(进程级, 惰性初始化)

    基于Redis SET NX EX, 支持多API实例跨进程互斥。
    TTL=300s防止持有者崩溃导致死锁。

    P1-4: 加固模式由 SESSION_LOCK_HARDENED 在构造期决定(切换需重启);
    关闭态沿用原TTL常量与旧语义, 开启态才读取 SESSION_LOCK_TTL_SECONDS。
    """
    global _redis_lock_singleton
    if _redis_lock_singleton is not _REDIS_LOCK_UNINITIALIZED:
        return _redis_lock_singleton  # type: ignore[return-value]
    hardened = is_session_lock_hardened()
    ttl = settings.session_lock_ttl_seconds if hardened else _SESSION_LOCK_LEGACY_TTL
    _redis_lock_singleton = RedisSessionLock(get_redis(), ttl=ttl, hardened=hardened)
    logger.info("RedisSessionLock singleton created: hardened=%s ttl=%ss", hardened, ttl)
    return _redis_lock_singleton  # type: ignore[return-value]


def get_sandbox_ttl_manager() -> SandboxTtlManager:
    """获取沙箱TTL管理器单例(进程级, 惰性初始化)

    基于Redis Sorted Set, 支持多实例共享+重启不丢失。
    在lifespan中启动/停止后台消费循环。
    """
    global _ttl_manager_singleton
    if _ttl_manager_singleton is not _TTL_MANAGER_UNINITIALIZED:
        return _ttl_manager_singleton  # type: ignore[return-value]
    _ttl_manager_singleton = SandboxTtlManager(get_redis())
    logger.info("SandboxTtlManager singleton created")
    return _ttl_manager_singleton  # type: ignore[return-value]


# ==================== 沙箱TTL泄漏对账(兜底) ====================
# 背景: 消费流程先ZREM再回调，历史实现回调失败只记warning不重排；复用沙箱
# 又会把队列条目直接删除。任一环节异常都会让"容器在跑但两个队列都没有记录"
# 的沙箱永久占用资源（实测多轮出现 running 30min+ 未回收）。
# 兜底策略: 周期性对账，凡"DB仍绑定 + 容器running + 两个TTL队列都无记录"的
# 会话，重新登记一次TTL；后续由正常消费流程回收。
_SANDBOX_TTL_RECONCILE_INTERVAL_SECONDS = 1800
_SANDBOX_TTL_RECONCILE_INITIAL_DELAY_SECONDS = 60
_sandbox_ttl_reconcile_task: Optional[asyncio.Task] = None


async def reconcile_sandbox_ttl() -> int:
    """一次性TTL对账，返回重新登记的会话数

    保守策略: 查询异常时跳过本轮（宁可晚回收，不可误删活跃沙箱）。
    """
    from app.infrastructure.external.sandbox.sandbox_cleanup import (
        SandboxContainerCleaner,
    )

    ttl_manager = get_sandbox_ttl_manager()
    agent_service = await get_agent_service()
    async with get_uow() as uow:
        bindings = await uow.session.list_sandbox_bindings()
    if not bindings:
        return 0

    cleaner = SandboxContainerCleaner.from_settings()
    running = await asyncio.to_thread(cleaner.list_aged_running_sandboxes, 0)
    running_names = {info.name for info in (running or [])}
    if not running_names:
        return 0

    repaired = 0
    for session_id, sandbox_id in bindings:
        if sandbox_id not in running_names:
            continue  # 容器已不存在(陈旧引用)，无需登记
        if await ttl_manager.is_scheduled(session_id):
            continue  # 队列中已有记录，正常消费流程会回收
        if await agent_service.refresh_sandbox_ttl(session_id):
            repaired += 1
            logger.warning(
                f"Session [{session_id}] sandbox [{sandbox_id}] not in any TTL queue, re-registered (leak fallback)"
            )
    return repaired


async def start_sandbox_ttl_reconcile() -> None:
    """启动TTL泄漏对账循环(每个API副本各跑一份，操作幂等)"""
    global _sandbox_ttl_reconcile_task
    if _sandbox_ttl_reconcile_task and not _sandbox_ttl_reconcile_task.done():
        return

    async def _loop() -> None:
        await asyncio.sleep(_SANDBOX_TTL_RECONCILE_INITIAL_DELAY_SECONDS)
        while True:
            try:
                repaired = await reconcile_sandbox_ttl()
                if repaired:
                    logger.info(f"Sandbox TTL reconcile completed: re-registered {repaired} sessions")
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.warning(f"Sandbox TTL reconcile error (non-blocking): {e}")
            await asyncio.sleep(_SANDBOX_TTL_RECONCILE_INTERVAL_SECONDS)

    _sandbox_ttl_reconcile_task = asyncio.create_task(_loop())


async def stop_sandbox_ttl_reconcile() -> None:
    """停止TTL泄漏对账循环"""
    global _sandbox_ttl_reconcile_task
    task = _sandbox_ttl_reconcile_task
    _sandbox_ttl_reconcile_task = None
    if task and not task.done():
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
