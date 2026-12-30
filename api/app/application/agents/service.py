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

"""Agent 会话应用服务

编排一轮会话的完整生命周期：会话锁与停止请求、任务创建与恢复、Agent 上下文与工具装配、事件流产出与失败落库。
按职责拆分为若干 mixin，本模块只保留构造与关停入口，对外仍以 `AgentService` 呈现。
"""
import logging
import asyncio
from app.core.config import get_settings
from app.domain.agents.core.token_counter import TokenCounter
from app.domain.app_config.models.app_config import A2AConfig, AgentConfig, DeepResearchConfig, FilePresentationConfig, MCPConfig, ToolExecutionConfig
from app.domain.files.services.presentation import FilePresentationService
from app.domain.ports.llm.json_parser import JSONParser
from app.domain.ports.llm.llm import LLM
from app.domain.ports.sandbox.sandbox import Sandbox
from app.domain.ports.search.search import ContentFetcher, SearchEngine
from app.domain.ports.storage.file_storage import FileStorage
from app.domain.ports.storage.uow import IUnitOfWork
from app.domain.ports.task.task import Task
from app.domain.skills.services.skill_service import SkillService
from app.domain.ports.runtime.providers import get_redis
from typing import Any, Callable, Dict, List, Optional, TYPE_CHECKING, Type

from app.application.agents.runtime.shared import RuntimeStateMixin
from app.application.agents.runtime.coordination import SessionCoordinationMixin
from app.application.agents.lifecycle.sandbox import SandboxLifecycleMixin
from app.application.agents.context.bot import BotOrchestrationMixin
from app.application.agents.context.tools import AgentToolAssemblyMixin
from app.application.agents.task.factory import TaskFactoryMixin
from app.application.agents.task.launcher import TaskLaunchMixin
from app.application.agents.chat.pipeline import ChatPipelineMixin
from app.application.agents.chat.wait import ChatTaskWaitMixin
from app.application.agents.chat.stream import ChatEventStreamMixin
from app.application.agents.lifecycle.session import SessionLifecycleMixin

if TYPE_CHECKING:
    from app.domain.ports.search.search_cache import ISearchCache
    from app.domain.ports.storage.tool_cache import IToolResultCache
    from app.domain.ports.storage.idempotent_tool_registry import IIdempotentToolRegistry
    from app.domain.ports.storage.session_prompt_cache import ISessionPromptCache
    from app.domain.app_config.models.app_config import LLMConfig
    from app.domain.files.services.sync_worker import FileSyncWorker
    from app.application.knowledge.service import KnowledgeService

logger = logging.getLogger(__name__)


class AgentService(
    RuntimeStateMixin,
    SessionCoordinationMixin,
    SandboxLifecycleMixin,
    BotOrchestrationMixin,
    AgentToolAssemblyMixin,
    TaskFactoryMixin,
    TaskLaunchMixin,
    ChatPipelineMixin,
    ChatTaskWaitMixin,
    ChatEventStreamMixin,
    SessionLifecycleMixin,
):
    """Agent服务,管理会话生命周期与任务调度"""

    # 排队执行服务(装配层注入; 类级默认值保证 __new__ 构造/单测实例同样可用)
    _queued_execution = None

    def __init__(
            self,
            uow_factory: Callable[[], IUnitOfWork],
            llm: Optional[LLM],
            agent_config: AgentConfig,
            mcp_config: MCPConfig,
            a2a_config: A2AConfig,
            sandbox_cls: Type[Sandbox],
            task_cls: Type[Task],
            json_parser: JSONParser,
            search_engine: SearchEngine,
            content_fetcher: ContentFetcher,
            file_storage: FileStorage,
            skill_service: SkillService,
            search_cache: Optional["ISearchCache"] = None,
            deep_research_config: Optional[DeepResearchConfig] = None,
            token_counter: Optional[TokenCounter] = None,
            context_window: int = 64000,
            planner_llm: Optional[LLM] = None,  # PlanAgent轻量化: 规划Agent专用LLM(可选)
            multimodal_llm: Optional[LLM] = None,  # 多模态LLM(可选): 浏览器visual_click视觉点击兜底,None时降级不可用
            fast_llm: Optional[LLM] = None,  # E1快慢分级: 轻量任务快档LLM(可选,意图分类/重排等,回退planner/主LLM)
            tool_cache: Optional["IToolResultCache"] = None,  # 工具结果缓存(可选)
            tool_execution_config: Optional[ToolExecutionConfig] = None,  # 工具并行执行配置(可选)
            idempotent_registry: Optional["IIdempotentToolRegistry"] = None,  # 幂等工具调用去重注册表(可选)
            file_presentation_config: Optional[FilePresentationConfig] = None,  # 文件展示策略配置(可选,None时默认配置)
            prompt_cache: Optional["ISessionPromptCache"] = None,  # 会话级提示词缓存(可选,L1内存+L2 Redis)
            sandbox_pool: Optional[Any] = None,  # 沙箱预热池(可选,None时降级为即时创建)
            redis_lock: Optional[Any] = None,  # 分布式会话锁(可选,None时降级为asyncio.Lock)
            ttl_manager: Optional[Any] = None,  # 分布式TTL管理器(可选,None时降级为asyncio.Task)
            user_api_key_provider: Optional[Callable] = None,  # B模式: 用户个人MCP API Key获取函数(异步,接收user_id与server_name返回key,供MCP调用注入)
            service_token_provider: Optional[Callable] = None,  # 服务级令牌: 获取函数(异步,接收MCPServerConfig返回client_credentials令牌,供service_account策略MCP)
            file_sync_worker: Optional["FileSyncWorker"] = None,  # 文件同步后台Worker(P1异步化,可选,None时Runner降级同步路径)
            knowledge_service: Optional["KnowledgeService"] = None,  # 知识库服务(可选,None时会话不注入知识库工具)
            llm_config: Optional["LLMConfig"] = None,  # U2: 部署LLM配置基底(Bot 版本覆盖模型时派生)
            worker_session_service_provider: Optional[Callable[[], Any]] = None,  # 组合根注入:Worker会话服务提供者
            session_wake_service_provider: Optional[Callable[[], Any]] = None,  # 组合根注入:会话唤醒服务提供者
            turn_model_resolver: Optional[Any] = None,  # 消息级模型解析器(模型目录为唯一事实源)
            model_usage_service: Optional[Any] = None,  # 模型用量/配额服务(与解析器同开关)
            credit_service: Optional[Any] = None,  # 积分额度服务(预检/结算,默认关闭开关控制)
    ) -> None:
        """构造函数，完成Agent服务初始化"""
        self._uow_factory = uow_factory
        # 不再持有共享UoW实例: DBUnitOfWork.__aenter__会覆盖self.db_session和仓库引用,
        # 并发请求(chat+SSE重连/多会话)同时进入async with self._uow:时相互踩踏,
        # 导致先进入的事务提交到被覆盖的session(用户消息UPDATE丢失根因)。
        # 所有UoW使用改为self._uow_factory()创建独立实例,保证并发隔离。
        self._llm = llm
        # U2 Bot 版本模型覆盖: 以部署LLM配置为基底派生,None时Bot模型覆盖不可用(降级主LLM)
        self._llm_config = llm_config
        self._bot_llm_cache: Dict[str, LLM] = {}
        self._planner_llm = planner_llm  # PlanAgent轻量化: 规划Agent专用LLM,None时PlannerReActFlow降级到llm
        self._multimodal_llm = multimodal_llm  # 多模态LLM: 浏览器visual_click视觉兜底,None时降级
        self._fast_llm = fast_llm  # E1快慢分级: 轻量任务快档LLM,None时消费方回退planner/主LLM
        self._tool_cache = tool_cache  # 工具结果缓存,None时BaseAgent不使用缓存
        self._tool_execution_config = tool_execution_config  # 工具并行执行配置,None时BaseAgent走串行路径
        self._idempotent_registry = idempotent_registry  # 幂等工具调用去重注册表,None时BaseAgent不使用去重
        self._prompt_cache = prompt_cache  # 会话级提示词缓存,None时MCP/A2A/Skills降级纯内存
        # 文件展示策略服务(集中化交付物过滤规则+交付前校验清单)
        # 共享实例: AgentService与SessionService使用同一份配置,保证过滤规则一致
        self._file_presentation = FilePresentationService(config=file_presentation_config)
        self._agent_config = agent_config
        # 会话级本地节点作用域(W2): {session_id: {"mode": str, "dirs": list}},
        # chat入参登记随轮次覆盖, 工具装配时读取;
        # Redis权威+本内存降级双写(见save/load_local_prefs), 修复跨副本丢失
        self._session_local_prefs: dict = {}
        # Redis客户端(lru_cache单例): 本地作用域权威层存取; None=单实例降级仅内存
        self._redis_client: Optional[Any] = get_redis()
        # 会话级客户端来源(AP): {session_id: "desktop"|"web"}, 桌面壳UA含
        # 桌面客户端标记(chat路由层识别)——交付方式按来源路由的登记处,
        # 随消息轮次覆盖(用户中途切换客户端, 下一轮即按新来源交付)
        self._session_client_origin: dict = {}
        # 本轮显式选择的技能ID(/ 调用): 仅新消息轮次登记, 任务创建时校验并注入
        self._session_selected_skill_ids: Dict[str, List[str]] = {}
        # 消息级模型选择: {session_id: model_id}, chat入口登记、任务创建时弹出;
        # 仅在注入 turn_model_resolver(模型目录开关开启)时生效, 否则恒为空
        self._session_turn_model: Dict[str, Optional[str]] = {}
        self._turn_model_resolver = turn_model_resolver
        self._model_usage_service = model_usage_service
        self._credit_service = credit_service
        # U4 群聊: 本轮 @ 直呼覆盖 {session_id: {"bot_id":..., "bot_version_id":...}},
        # chat 入口登记、_create_task 消费(弹出); 仅群聊轮次使用,普通会话零影响
        self._session_bot_overrides: Dict[str, Dict[str, str]] = {}
        # U4 群聊身份打标: {session_id: {bot_id/bot_name/bot_avatar_url}},
        # 任务创建时按本轮实际执行的 Bot 写入,输出流消费时给助手消息打标
        self._session_bot_identity: Dict[str, Dict[str, str]] = {}
        # S1子预算覆盖: {派生会话id: {工具名: 额度}}, 仅本副本内存生效
        # (Worker由本进程派生并执行,无需跨副本);登记后在该会话下一轮构建时生效
        self._session_tool_budgets: Dict[str, Dict[str, int]] = {}
        # U6 共享上下文投影: {会话id: 提示块}，只进系统提示词，不落记忆；
        # 群聊轮次按 session_events 实时投影，Worker 由父群投影后登记
        self._session_shared_context: Dict[str, str] = {}
        self._mcp_config = mcp_config
        self._a2a_config = a2a_config
        self._sandbox_cls = sandbox_cls
        self._task_cls = task_cls
        self._json_parser = json_parser
        self._search_engine = search_engine
        self._content_fetcher = content_fetcher
        self._search_cache = search_cache
        self._deep_research_config = deep_research_config
        self._file_storage = file_storage
        self._skill_service = skill_service
        self._knowledge_service = knowledge_service  # 知识库服务(可选,无库会话零注入)
        self._token_counter = token_counter
        self._context_window = context_window
        self._session_locks: Dict[str, asyncio.Lock] = {}
        # S4.1 TTL单轨化: TTL已收敛至Redis ttl_manager,此字典不再使用,
        # 保留仅为既有测试/外部引用兼容(test_constructor_contracts等),恒为空
        self._sandbox_ttl_tasks: Dict[str, asyncio.Task] = {}
        # 字典并发保护锁: _session_locks的读-改-写操作
        # 在多协程并发下需要原子性保护，避免竞态导致锁实例被覆盖
        self._locks_guard = asyncio.Lock()
        # 沙箱空闲销毁TTL(秒): 从配置读取,支持.env/环境变量覆盖,默认2小时(7200秒)。
        # 会话结束后延迟销毁沙箱,TTL内续接会话可复用(取消延迟销毁任务)。
        self._sandbox_idle_ttl_seconds: int = get_settings().sandbox_idle_ttl_seconds
        # 沙箱预热池(可选): 预创建待命沙箱消除冷启动,None时降级为即时创建
        self._sandbox_pool = sandbox_pool
        # 沙箱休眠配置: 二级TTL防OOM(一级休眠释放CPU,二级销毁释放内存)
        settings = get_settings()
        self._sandbox_hibernate_enabled: bool = settings.sandbox_hibernate_enabled
        self._sandbox_hibernate_ttl_seconds: int = settings.sandbox_hibernate_ttl_seconds
        self._sandbox_destroy_ttl_seconds: int = settings.sandbox_destroy_ttl_seconds
        # 分布式会话锁(可选): Redis SET NX EX,支持多进程互斥,None时降级为asyncio.Lock
        self._redis_lock = redis_lock
        # 分布式TTL管理器(可选): Redis Sorted Set,支持多实例+重启不丢失,None时降级为asyncio.Task
        self._ttl_manager = ttl_manager
        # 复用redis_lock底层RedisClient实现跨实例停止标记
        # redis_lock=None(降级场景)时为None,停止标记退化为进程内set(仅单实例有效)
        self._redis_client = redis_lock.redis_client if redis_lock else None
        # 停止请求标记(进程内快路径缓存+Redis跨实例共享)
        # _create_task在后台shield中执行时,stop_session无法取消未启动的task。
        # 通过此标记,_create_task完成后检查并跳过task.invoke()。
        # 进程内set作为快路径缓存(命中即返回避免查Redis);Redis为权威源(跨实例共享),
        # TTL=300s覆盖_CREATE_TASK_TIMEOUT(120s)+余量,防止僵尸标记长期占用。
        self._stop_requested: set[str] = set()
        # SSO集成: 用户级 API Key 获取函数(user_api_key策略MCP凭证)
        # _create_task时传递给AgentTaskRunner→MCPTool,使MCP调用业务系统时注入用户凭证
        self._user_api_key_provider = user_api_key_provider
        # 服务级令牌获取函数(_create_task时传递给AgentTaskRunner→MCPTool,
        # 供service_account策略MCP服务自动获取client_credentials凭证)
        self._service_token_provider = service_token_provider
        # P1文件异步同步: 后台Worker(会话粘性上传/退避重试/对账恢复/销毁守卫)
        self._file_sync_worker = file_sync_worker
        # 僵尸会话恢复后台任务(定时检测RUNNING/PENDING超时会话并标记COMPLETED)
        self._zombie_recovery_task: Optional[asyncio.Task] = None
        # 同会话排队执行(P1-3): 装配层在开关开启时注入; None 时全链路与现状一致
        self._queued_execution = None
        # 组合根注入的惰性服务提供者(应用层不依赖 bootstrap,避免反向依赖)
        self._worker_session_service_provider = worker_session_service_provider
        self._session_wake_service_provider = session_wake_service_provider
        logger.info("AgentService initialized successfully")

    def set_queued_execution(self, service) -> None:
        """注入排队执行服务(装配层调用; 开关关闭时不注入, 全部排队路径不进入)

        Args:
            service: 服务对象
        """
        self._queued_execution = service

    async def shutdown(self) -> None:
        """关闭Agent服务"""
        logger.info("clearing all session task resources and releasing")

        # 0.停止僵尸会话恢复后台任务
        await self.stop_zombie_recovery()

        # 1.销毁所有任务（含沙箱）— TTL已单轨化至Redis,无需进程内清理
        await self._task_cls.destroy()
        logger.info("all session task resources cleared successfully")
