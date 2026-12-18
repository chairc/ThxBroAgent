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

"""Agent 任务运行时。

在后台任务中执行一轮会话：沙箱准备、Skills 同步、工具装配、Flow 执行、事件产出、交付物扫描、取消与看门狗收口。
"""
import asyncio
import logging
import sys
import time
from typing import Any, Dict, List, AsyncGenerator, Callable, BinaryIO, Optional, TYPE_CHECKING

from pydantic import TypeAdapter

from app.core.config import get_settings
from app.core.i18n import localized

from app.domain.ports.integration.browser import Browser
from app.domain.ports.storage.file_storage import FileStorage
from app.domain.ports.llm.json_parser import JSONParser
from app.domain.ports.llm.llm import LLM
from app.domain.ports.sandbox.sandbox import Sandbox
from app.domain.ports.sandbox.contract import SANDBOX_UPLOAD_DIR
from app.domain.ports.search.search import ContentFetcher, SearchEngine
from app.domain.ports.task.task import TaskRunner, Task
from app.domain.ports.task.callback import TaskCallbackManager
from app.domain.app_config.models.app_config import AgentConfig, MCPConfig, A2AConfig, DeepResearchConfig, ToolExecutionConfig
from app.domain.sessions.models.event import ErrorEvent, Event, MessageEvent, BaseEvent, ToolEvent, \
    SandboxScanEvent, FileEvent
from app.domain.files.models.file import File
from app.domain.files.media.image_types import is_supported_image
from app.domain.sessions.models.message import Message, AttachmentImage
from app.domain.sessions.models.plan import Step
from app.domain.sessions.models.session import SessionStatus
from app.domain.ports.storage.uow import IUnitOfWork
from app.domain.ports.runtime.providers import create_session_spill_registry
from app.domain.files.services.sync_worker import FileSyncWorker
from app.domain.files.services.presentation import FilePresentationService
from app.domain.agents.orchestration.planner_react_flow import PlannerReActFlow
from app.domain.observability import MetricsCollector
from app.domain.skills.services.skill_service import SkillService
from app.domain.agents.tools.a2a import A2ATool
from app.domain.bots.runtime.run_registry import get_bot_run_registry
from app.domain.bots.routing.role_router import BotRoleRouter
from app.domain.agents.tools.drive import DriveTool
from app.domain.agents.tools.knowledge import KnowledgeTool
from app.domain.agents.tools.local_shell import LocalShellTool
from app.domain.agents.tools.session_recall import SessionRecallTool
from app.domain.agents.tools.user_memory import UserMemoryTool
from app.domain.agents.tools.mcp import MCPTool
from app.domain.agents.tools.skill import SkillTool
from app.domain.agents.tools.tool_result_archiver import ToolResultArchiver
from app.domain.agents.tools.tool_approval import (
    ToolApprovalGate,
    is_enforce_canary,
    resolve_bot_approval_ratio,
)
from app.domain.sessions.context.store import ContextStore
from app.domain.agents.runtime.watchdog_service import WatchdogService
from app.domain.agents.core.token_counter import TokenCounter
from app.domain.ports.llm.usage import llm_usage_scope

# 7.0巨类拆分(第一步): 交付/媒体/取消协作组件(方法体已迁移,本类保留薄委托门面,
# 行为与拆分前字节级一致;SessionLifecycleGuard/SandboxBootstrap为收官轮组件)
from app.domain.files.delivery.delivery_coordinator import (
    DeliveryCoordinator,
    FILE_SYNC_MAX_RETRIES as _FILE_SYNC_MAX_RETRIES,
    INTERMEDIATE_PATH_PREFIXES as _INTERMEDIATE_PATH_PREFIXES,
    extract_deliverable_paths as _extract_deliverable_paths_impl,
    get_stream_size as _get_stream_size_impl,
    sanitize_filename as _sanitize_filename_impl,
)
# 兼容re-export: 既有测试经Runner模块名引用交付常量(单一定义点在delivery组件)
from app.domain.files.delivery.delivery_coordinator import (
    FILE_SIZE_BLOCK_THRESHOLD as _FILE_SIZE_BLOCK_THRESHOLD,
    FILE_CONTENT_SSE_MAX as _FILE_CONTENT_SSE_MAX,
    ATTACHMENT_SYNC_CONCURRENCY as _ATTACHMENT_SYNC_CONCURRENCY,
    MAX_MESSAGE_IMAGES as _MAX_MESSAGE_IMAGES,
    STEP_RESULT_FILE_PATH_PATTERN as _STEP_RESULT_FILE_PATH_PATTERN,
)

from app.domain.files.media.media_coordinator import (
    MediaCoordinator,
    extract_browser_op_summary as _extract_browser_op_summary_impl,
)
# 7.0巨类拆分(第二步): 工具事件展示与Flow事件泵协作组件
from app.domain.sessions.events.flow_event_pump import FlowEventPump, poll_shell_console
from app.domain.sessions.events.tool_event_presenter import ToolEventPresenter
from app.domain.sessions.lifecycle.cancellation_coordinator import CancellationCoordinator
from app.domain.sessions.lifecycle.session_lifecycle_guard import SessionLifecycleGuard
from app.domain.agents.runtime.sandbox_bootstrap import SandboxBootstrap
from app.domain.agents.tools.worker_delegate import WorkerDelegateTool

if TYPE_CHECKING:
    from app.domain.ports.search.search_cache import ISearchCache
    from app.domain.ports.storage.tool_cache import IToolResultCache
    from app.domain.ports.storage.idempotent_tool_registry import IIdempotentToolRegistry
    from app.domain.ports.storage.session_prompt_cache import ISessionPromptCache
    from app.domain.ports.media.image_compressor import IImageCompressor
    from app.domain.agents.tools.skill_authoring import SkillAuthoringTool

# 兼容 re-export: 测试与外部模块经 Runner 模块名引用交付常量, 显式声明导出
__all__ = [
    "_ATTACHMENT_SYNC_CONCURRENCY",
    "_FILE_CONTENT_SSE_MAX",
    "_FILE_SIZE_BLOCK_THRESHOLD",
    "_INTERMEDIATE_PATH_PREFIXES",
    "_MAX_MESSAGE_IMAGES",
    "_STEP_RESULT_FILE_PATH_PATTERN",
]

logger = logging.getLogger(__name__)

# 截图策略常量已随MediaCoordinator迁移(media/media_coordinator.py);
# 文件交付常量已随DeliveryCoordinator迁移(delivery/delivery_coordinator.py);
# 停止检查节流已随CancellationCoordinator迁移(lifecycle/cancellation_coordinator.py)

# 技能脚本增量同步: 逻辑已抽至skill_script_sync(runner与沙箱预热池共用,
# 首响应优化), 本文件仅保留薄委托方法(任务启动路径增量校验兜底)

# Shell 输出流式轮询配置(改进B)
# 工具执行期间周期性读取已产生的 console_records 增量推送,平衡实时性与沙箱压力
_SHELL_POLL_INTERVAL_SECONDS = 1.0  # 轮询间隔(秒)


def _attachment_prompt_ref(attachment: "File") -> str:
    """构建LLM可见的附件引用: 沙箱路径 + OSS地址(如有)

    多模态等URL类MCP工具无法访问沙箱路径,附件的OSS地址必须随路径一并提供,
    避免LLM因找不到可用URL而将用户附件上传到第三方图床(数据泄露)。
    格式与历史交付物注入(planner_react._inject_deliverables_context)保持一致。
    """
    path = attachment.filepath or f"{SANDBOX_UPLOAD_DIR}/{attachment.filename}"
    oss_key = getattr(attachment, "key", "")
    return f"{path} (OSS: {oss_key})" if oss_key else path


class AgentTaskRunner(TaskRunner):
    """基于Agent智能体的任务运行器"""

    def __init__(
            self,
            uow_factory: Callable[[], IUnitOfWork],  # uow模块
            llm: LLM,  # 大语言模型
            agent_config: AgentConfig,  # 智能体配置
            mcp_config: MCPConfig,  # mcp配置
            a2a_config: A2AConfig,  # a2a配置
            session_id: str,  # 会话id
            file_storage: FileStorage,  # 文件存储桶
            json_parser: JSONParser,  # json解析器
            browser: Browser,  # 浏览器
            search_engine: SearchEngine,  # 搜索引擎
            content_fetcher: ContentFetcher,  # 网页正文抓取器
            sandbox: Sandbox,  # 沙箱
            skill_service: SkillService,  # 技能服务
            search_cache: Optional["ISearchCache"] = None,  # 搜索结果缓存(可选)
            deep_research_config: Optional[DeepResearchConfig] = None,  # 深度研究配置(可选)
            token_counter: Optional[TokenCounter] = None,  # token计数器(可选)
            context_window: int = 64000,  # 上下文窗口大小(token)
            planner_llm: Optional[LLM] = None,  # PlanAgent轻量化: 规划Agent专用LLM(可选)
            fast_llm: Optional[LLM] = None,  # E1快慢分级: 轻量任务快档LLM(可选,任务分类等,回退planner)
            tool_cache: Optional["IToolResultCache"] = None,  # 工具结果缓存(可选)
            tool_execution_config: Optional[ToolExecutionConfig] = None,  # 工具并行执行配置(可选)
            idempotent_registry: Optional["IIdempotentToolRegistry"] = None,  # 幂等工具调用去重注册表(可选)
            metrics_collector: Optional[MetricsCollector] = None,  # 可观测性指标收集器(可选),None时内部创建
            callback_manager: Optional[TaskCallbackManager] = None,  # 异步任务回调管理器(可选)
            # 异步工具句柄注册表工厂(可选): 由组合根注入, 领域层不直接构造基础设施实现
            async_handle_registry_factory: Optional[Callable[[], Any]] = None,
            # E3进程内完成回流通知器(可选,asyncio降级/MCP后台轮询路径专用:
            # 该类路径不经沙箱回调端点,完成后由此通知器驱动挂起会话唤醒;
            # 由application层注入闭包,内部解析SessionWakeService并后台派发)
            async_completion_notifier: Optional[Callable[[str, dict], Any]] = None,
            file_presentation: Optional[FilePresentationService] = None,  # 文件展示策略服务(可选,默认FilePresentationService())
            prompt_cache: Optional["ISessionPromptCache"] = None,  # 会话级提示词缓存(可选,L1内存+L2 Redis)
            user_id: Optional[str] = None,  # 用户ID(B模式: 按(用户,服务)注入其个人MCP API Key)
            user_api_key_provider: Optional[Callable] = None,  # 用户个人MCP API Key获取函数(异步,接收user_id与server_name返回key)
            service_token_provider: Optional[Callable] = None,  # 服务级令牌获取函数(异步,接收MCPServerConfig返回client_credentials令牌)
            file_sync_worker: Optional[FileSyncWorker] = None,  # 文件同步后台Worker(P1异步化,可选,None时降级同步路径)
            stop_checker: Optional[Callable[[str], Any]] = None,  # 跨副本停止标记检查器(异步,接收session_id返回bool,可选)
            knowledge_tool: Optional["KnowledgeTool"] = None,  # 知识库工具(可选,用户无启用库时为None)
            drive_tool: Optional["DriveTool"] = None,  # 文件库工具(可选,开关关闭时为None)
            session_recall_tool: Optional["SessionRecallTool"] = None,  # 跨会话召回工具(可选,服务未注入时为None)
            local_shell_tool: Optional["LocalShellTool"] = None,  # 本地节点Shell工具(可选,节点离线时为None)
            prefer_local: bool = False,  # S4本机任务会话: 提示词按目标环境强化本机路由(可选)
            client_origin: str = "web",  # 会话客户端来源(BJ: 离线时桌面来源注入降级提示)
            user_memory_tool: Optional["UserMemoryTool"] = None,  # 用户长期记忆工具(可选,L2)
            skill_authoring_tool: Optional["SkillAuthoringTool"] = None,  # 技能沉淀工具(可选)
            skill_guide_provider: Optional[Callable] = None,  # 个人技能指南加载(可选,同名优先)
            selected_skills: Optional[List[dict]] = None,  # 本轮 / 选择的技能(仅本轮注入)
            worker_delegate_tool: Optional["WorkerDelegateTool"] = None,  # S1 Worker委派工具(可选,None时关闭零行为变化)
            # U2 Bot 运行时: None=普通会话,提示词/工具列表零变化
            bot_persona: Optional[str] = None,
            bot_tool_policy: Optional[Any] = None,
            # U7 Bot 预算追踪器(None=开关关闭/无限额,零行为变化)
            bot_budget: Optional[Any] = None,
            # U7 Bot 审批策略(None=未配置,零行为变化)
            bot_approval: Optional[Any] = None,
            # 图片压缩器(组合根注入; None 时 view_image/图片附件直发降级跳过)
            image_compressor: Optional["IImageCompressor"] = None,
            # 本轮模型用量累加器(None=未选用官方/个人模型或模型目录关闭)
            turn_usage_accumulator: Optional[Any] = None,
            # 本轮积分用量累加器(None=积分开关关闭)
            credit_accumulator: Optional[Any] = None,
            # 本轮模型解析结果(None=部署主模型; 仅用于消息标识与视觉降级提示)
            turn_model_meta: Optional[Any] = None,
    ) -> None:
        """构造函数，完成Agent任务运行器的创建"""
        self._uow_factory = uow_factory
        # 多模态直发链路(会话d7316424根因): 必须保存llm引用,
        # _build_message_image_parts依赖self._llm.supports_images判定是否
        # 构建用户图片附件;原实现漏存导致守卫恒空,图片直发在生产环境失效
        # (单测用__new__绕过构造函数手工塞属性,未能暴露断链)
        self._llm = llm
        self._session_id = session_id
        self._turn_usage_accumulator = turn_usage_accumulator
        self._credit_accumulator = credit_accumulator
        self._turn_model_meta = turn_model_meta
        self._sandbox = sandbox
        # 图片压缩能力由组合根注入, 领域层不直接依赖基础设施实现
        self._image_compressor = image_compressor
        # 跨副本停止感知: 执行副本runner通过检查器感知其它副本设置的停止请求
        # (agent_service._is_stop_requested: 进程内set快路径+Redis跨实例慢路径)
        self._stop_checker = stop_checker
        self._last_stop_check_at: float = 0.0  # 上次停止标记检查时间(monotonic,节流用)
        # P1文件异步同步: Worker注入+配置开关同时满足才走异步登记路径
        self._file_sync_worker = file_sync_worker
        self._file_sync_async = file_sync_worker is not None and get_settings().file_sync_async_enabled
        # 本轮任务已登记文件(路径→快照): 会话内幂等去重+P5语义升级依据
        self._known_sync_files: Dict[str, File] = {}
        # P5附件语义集合: 出现在任一attachments声明中的路径视为最终交付物
        self._attachment_paths: set = set()
        # 本轮用户消息文本(交付格式意图判定: 编程/可视化任务的.py/.md等是合法交付物)
        self._user_message_text: str = ""
        # 当前任务实例(discovered事件推送与Worker任务携带输出流用)
        self._task: Optional[Task] = None
        self._agent_config = agent_config  # 保存引用供 _run_flow/_handle_tool_event 读取流式开关
        self._mcp_config = mcp_config
        # 批次 26: 传递 session_id 启用 MCP_POLL_STATS 统计收集
        # MCP工具直接加载,无需prompt_cache(原桥接工具search/describe缓存已移除)
        # B模式集成: 传递 user_id + user_api_key_provider,使MCPTool按(用户,服务)注入个人密钥
        self._user_id = user_id  # C4效果回流: 技能使用记录归属用户
        # E3异步工具事件化: 开关开启且回调管理器可用时构建句柄注册表
        # (Shell P11/asyncio降级与MCP自动转异步的启动绑定 + task_wait挂起 + 回流唤醒);
        # 关闭时None保持既有阻塞等待语义(行为与改造前一致)
        self._async_handle_registry = self._build_async_handle_registry(
            agent_config, callback_manager, async_handle_registry_factory,
        )
        self._mcp_tool = MCPTool(
            sandbox=sandbox,
            callback_manager=callback_manager,
            session_id=session_id,
            user_id=user_id,
            user_api_key_provider=user_api_key_provider,
            service_token_provider=service_token_provider,
            async_handle_registry=self._async_handle_registry,
            async_completion_notifier=async_completion_notifier,
        )
        self._a2a_config = a2a_config
        # 传递 prompt_cache 启用 A2A agent cards Redis 持久化(避免每次初始化网络请求)
        # Q3: 注入会话标识与Bot运行注册表,委派时登记心跳/终态并做深度护栏
        self._a2a_tool = A2ATool(
            prompt_cache=prompt_cache,
            session_id=session_id,
            bot_run_registry=get_bot_run_registry(),
        )
        # S3群任务角色路由: 子任务可按岗位路由到群内远端Bot(鉴权/深度/心跳复用
        # A2ATool既有链路)。未配置A2A服务时不绑定,保持纯本地Worker语义
        self._worker_delegate_tool = worker_delegate_tool
        if worker_delegate_tool is not None and getattr(a2a_config, "a2a_servers", None):
            worker_delegate_tool.bind_bot_routing(
                role_router=self._route_bot_role,
                remote_delegate=self._delegate_remote_bot,
            )
        # 超长工具结果外置归档器(truncate-and-store): 截断管线前落盘完整原文,
        # message留read_file恢复引用; 沙箱写入失败自动降级纯截断
        self._tool_result_archiver = ToolResultArchiver(
            sandbox=sandbox, session_id=session_id,
        )
        # E4 Inline & Spill: 会话级溢出句柄登记处(超长工具结果句柄化+recall召回)
        # 写穿Redis共享登记以支持跨副本召回;具体实现由组合根经运行时端口注册,
        # 领域层不直接依赖基础设施;未注册(单测/独立运行)时降级进程内,
        # 消息中的归档路径仍可read_file直读,不影响归档主链路
        try:
            spill_registry = create_session_spill_registry()
        except Exception as e:
            spill_registry = None
            logger.warning(
                f"Session [{session_id}] E4 handle shared registry unavailable (fallback to this replica's memory, cross-replica recall unavailable): {e}"
            )
        self._context_store = ContextStore(
            session_id=session_id, spill_registry=spill_registry,
        )
        # Q3工具审批门禁: off时None零行为变化;observe=旁路审计,enforce=高危
        # 逐次批准(放行状态经审计表跨副本共享,agent实例重建不丢失)。
        # enforce灰度: 按会话稳定哈希+工具白名单放量,未命中者本会话降级observe;
        # 回滚=ratio置0或mode回observe(配置热更新后新会话生效)
        self._tool_approval_gate = None
        approval_mode = agent_config.tool_approval_mode
        if approval_mode == "enforce" and not is_enforce_canary(
                session_id, agent_config.tool_approval_enforce_ratio):
            approval_mode = "observe"
            logger.info(
                f"Session [{session_id}] Q3 approval did not hit the enforce canary ratio "
                f"({agent_config.tool_approval_enforce_ratio}%), this session falls back to observe"
            )
        # U7 Bot 审批: 显式策略默认全量生效，canary_percent<100 仅用于灰度放量。
        # 不再继承全局审批灰度比例：全局默认 ratio=0 会让 Bot 显式配置的
        # ask/deny 被静默跳过，与“Bot ask 即使全局 observe 也拦截”不符。
        # 命中后即使全局 off/observe 也要构建门禁，保证 Bot ask 能拦截、
        # Bot deny 不被审批绕过。
        bot_effective = None
        if bot_approval is not None:
            bot_ratio = resolve_bot_approval_ratio(bot_approval)
            bot_active = bool(getattr(bot_approval, "rules", None)) or (
                getattr(bot_approval, "mode", "inherit") != "inherit"
            )
            if bot_active and is_enforce_canary(session_id, bot_ratio):
                bot_effective = bot_approval
                logger.info(
                    f"Session [{session_id}] Bot approval policy is now active (ratio={bot_ratio})"
                )
            elif bot_active:
                logger.info(
                    f"Session [{session_id}] Bot approval did not hit the canary ratio ({bot_ratio}%), disabled for this session"
                )
        if approval_mode != "off" or bot_effective is not None:
            self._tool_approval_gate = ToolApprovalGate(
                uow_factory=uow_factory,
                session_id=session_id,
                user_id=user_id,
                mode=approval_mode if approval_mode != "off" else "observe",
                effect_overrides=agent_config.tool_effect_overrides,
                enforce_tools=agent_config.tool_approval_enforce_tools,
                bot_approval=bot_effective,
            )
            logger.info(
                f"Session [{session_id}] Q3 tool approval gate enabled (mode={approval_mode}, "
                f"bot={'on' if bot_effective is not None else 'off'})"
            )
        # Q1进展监督(Watchdog): 规则层常开+fast档语义复核;开关关闭时None(零开销)
        # 复用E1快慢分级档位: fast→planner逐级回退,语义评估走轻量模型
        self._watchdog = WatchdogService(
            session_id=session_id,
            fast_llm=fast_llm or planner_llm,
            intervention_mode=agent_config.watchdog_intervention_mode,
        ) if agent_config.watchdog_enabled else None
        self._skill_tool = SkillTool(skill_service, skill_guide_provider=skill_guide_provider)
        self._file_storage = file_storage
        self._browser = browser
        self._shell_console_sent_count: Dict[str, int] = {}
        self._last_browser_screenshot_time: float = 0.0  # 上次浏览器截图时间戳(用于节流)
        # 可观测性: 默认创建独立实例(确保即使未显式注入也有指标收集)
        # 传入时复用调用方实例(便于跨组件聚合),None时创建独立实例
        self._metrics = metrics_collector if metrics_collector is not None else MetricsCollector(session_id=session_id)
        self._flow = PlannerReActFlow(
            uow_factory=uow_factory,
            llm=llm,
            agent_config=agent_config,
            session_id=session_id,
            json_parser=json_parser,
            browser=browser,
            sandbox=sandbox,
            search_engine=search_engine,
            content_fetcher=content_fetcher,
            search_cache=search_cache,
            deep_research_config=deep_research_config,
            mcp_tool=self._mcp_tool,
            a2a_tool=self._a2a_tool,
            skill_tool=self._skill_tool,
            skill_service=skill_service,
            token_counter=token_counter,
            context_window=context_window,
            planner_llm=planner_llm,  # PlanAgent轻量化: 透传规划Agent专用LLM
            fast_llm=fast_llm,  # E1快慢分级: 透传轻量任务快档LLM(任务分类优先走fast档)
            tool_cache=tool_cache,  # 工具结果缓存: 透传
            tool_execution_config=tool_execution_config,  # 工具并行执行: 透传配置
            idempotent_registry=idempotent_registry,  # 幂等工具调用去重注册表: 透传
            metrics_collector=self._metrics,  # 可观测性指标收集器: 透传给Flow与Agents
            callback_manager=callback_manager,  # 异步任务回调管理器: 透传
            file_presentation=file_presentation,  # 文件展示策略服务: 透传(集中化交付物过滤+校验)
            prompt_cache=prompt_cache,  # 会话级提示词缓存: 透传(延迟注入A2A能力摘要)
            knowledge_tool=knowledge_tool,  # 知识库工具: 透传(用户无启用库时为None)
            drive_tool=drive_tool,  # 文件库工具: 透传(开关关闭时为None)
            session_recall_tool=session_recall_tool,  # 跨会话召回工具: 透传(服务未注入时为None)
            local_shell_tool=local_shell_tool,  # 本地节点Shell工具: 透传(节点离线时为None)
            prefer_local=prefer_local,  # S4本机任务路由: 透传(提示词按目标环境强化)
            client_origin=client_origin,  # BJ: 会话客户端来源透传(离线时桌面来源降级提示)
            user_memory_tool=user_memory_tool,  # 用户长期记忆工具: 透传(L2记忆闭环)
            skill_authoring_tool=skill_authoring_tool,  # 技能沉淀工具: 透传
            selected_skills=selected_skills or [],  # / 选择技能: 仅本轮注入
            worker_delegate_tool=worker_delegate_tool,  # S1 Worker委派工具: 透传(None时关闭)
            tool_result_archiver=self._tool_result_archiver,  # 超长结果归档器: 透传给ReActAgent
            context_store=self._context_store,  # E4溢出句柄登记处: 透传(归档引用注入句柄+摘要+召回工具注册)
            tool_approval_gate=self._tool_approval_gate,  # Q3工具审批门禁: 透传(None时off零行为变化)
            watchdog=self._watchdog,  # Q1进展监督器: 透传(None时Flow零监督开销)
            async_handle_registry=self._async_handle_registry,  # E3异步句柄注册表: 透传(None时task_wait阻塞等待)
            async_completion_notifier=async_completion_notifier,  # E3进程内完成回流通知器: 透传Shell asyncio路径
            bot_persona=bot_persona,  # U2 Bot 固定人设(None时零变化)
            bot_tool_policy=bot_tool_policy,  # U2 Bot 工具策略(None时零变化)
            bot_budget=bot_budget,  # U7 Bot 预算(None时零变化)
            image_compressor=image_compressor,  # 图片压缩能力: 透传供FileTool使用
        )
        # 7.0巨类拆分(第一步): 交付/媒体/取消协作组件(宿主回指模式,行为零变化);
        # 经下方同名单属性惰性访问,兼容绕过__init__构造的测试实例
        self._delivery_comp = DeliveryCoordinator(self)
        self._media_comp = MediaCoordinator(self)
        self._cancellation_comp = CancellationCoordinator(self)
        self._lifecycle_comp = SessionLifecycleGuard(self)
        self._bootstrap_comp = SandboxBootstrap(self)

    def _build_async_handle_registry(
            self,
            agent_config: AgentConfig,
            callback_manager: Optional[TaskCallbackManager],
            factory: Optional[Callable[[], Any]],
    ) -> Optional[Any]:
        """构建异步工具句柄注册表

        开关关闭、回调管理器缺失或工厂未注入时返回 None，保持既有阻塞等待语义

        Args:
            agent_config: 智能体配置
            callback_manager: 异步任务回调管理器
            factory: 组合根注入的注册表工厂

        Returns:
            注册表实例；降级时返回 None
        """
        if not (agent_config.async_tool_enabled and callback_manager is not None):
            return None
        if factory is None:
            logger.warning(f"Session [{self._session_id}] E3 handle registry factory not injected (fallback to blocking wait)")
            return None
        try:
            registry = factory()
            logger.info(f"Session [{self._session_id}] E3 async tool eventization enabled (suspend + wake-up on callback)")
            return registry
        except Exception as e:
            logger.warning(f"Session [{self._session_id}] E3 handle registry build failed (fallback to blocking wait): {e}")
            return None

    # ---- 7.0拆分组件访问器(惰性构建,兼容__new__绕构造的测试实例) ----

    @property
    def _delivery(self) -> "DeliveryCoordinator":
        """交付协调组件(文件交付链)"""
        comp = self.__dict__.get("_delivery_comp")
        if comp is None:
            comp = self.__dict__["_delivery_comp"] = DeliveryCoordinator(self)
        return comp

    @property
    def _media(self) -> "MediaCoordinator":
        """媒体协调组件(截图节流/图片上传)"""
        comp = self.__dict__.get("_media_comp")
        if comp is None:
            comp = self.__dict__["_media_comp"] = MediaCoordinator(self)
        return comp

    @property
    def _cancellation(self) -> "CancellationCoordinator":
        """取消协调组件(跨副本停止/取消收尾)"""
        comp = self.__dict__.get("_cancellation_comp")
        if comp is None:
            comp = self.__dict__["_cancellation_comp"] = CancellationCoordinator(self)
        return comp

    @property
    def _lifecycle(self) -> "SessionLifecycleGuard":
        """会话生命周期守卫(心跳/写库侧效应/降级总结/终局副作用)"""
        comp = self.__dict__.get("_lifecycle_comp")
        if comp is None:
            comp = self.__dict__["_lifecycle_comp"] = SessionLifecycleGuard(self)
        return comp

    @property
    def _bootstrap(self) -> "SandboxBootstrap":
        """运行时引导器(沙箱/技能/A2A/MCP初始化与工具清理)"""
        comp = self.__dict__.get("_bootstrap_comp")
        if comp is None:
            comp = self.__dict__["_bootstrap_comp"] = SandboxBootstrap(self)
        return comp

    @property
    def budget_tracker(self):
        """当前Flow的工具预算追踪器(供Worker委派读取父会话剩余额度)"""
        return getattr(self._flow, "_budget_tracker", None)

    # ---------- S3群任务角色路由 ----------

    def _route_bot_role(self, instruction: str, role: Optional[str]) -> Optional[str]:
        """按岗位解析目标Bot(成员快照=当前A2A卡片∩出站鉴权可用)

        每次委派时按当时卡片重建路由器: A2A卡片运行时才拉取/刷新,固定构造期
        快照会漏掉后到的成员。无管理器/无可用成员时返回None(回落本地Worker)。
        """
        manager = getattr(self._a2a_tool, "manager", None)
        if manager is None:
            return None
        return BotRoleRouter.from_agent_cards(
            manager.agent_cards,
            is_blocked=lambda agent_id: manager.delegation_block(agent_id) is not None,
        ).route(instruction, role)

    async def _delegate_remote_bot(self, agent_id: str, instruction: str) -> Dict[str, Any]:
        """把单条子任务委派给群内远端Bot(复用delegate_remote_agents:鉴权/深度/心跳)"""
        result = await self._a2a_tool.delegate_remote_agents(
            [{"agent_id": agent_id, "query": instruction}],
        )
        data = result.data if isinstance(result.data, dict) else {}
        items = data.get("results") or []
        item = items[0] if items and isinstance(items[0], dict) else {}
        success = bool(item.get("success"))
        summary = str(item.get("text") or "").strip()
        if not summary:
            summary = str(result.message or "").strip() or (
                "远程Bot执行完成" if success else f"远程Bot[{agent_id}]执行失败"
            )
        return {
            "success": success,
            "summary": summary,
            "files": [],
            "session_id": "",
        }

    async def _put_and_add_event(self, task: Task, event: Event) -> None:
        """往指定任务的消息队列中添加事件"""
        # 1.往任务的输出消息队列中新增事件
        event_id = await task.output_stream.put(event.model_dump_json())
        event.id = event_id

        # 2.流式delta事件仅推送SSE，不持久化DB（历史回放只看完整事件）
        # 改进A: 思考增量(MessageEvent.is_streaming) + 改进B: shell轮询增量(ToolEvent.is_streaming)
        if isinstance(event, (MessageEvent, ToolEvent)) and getattr(event, "is_streaming", False):
            return

        # 3.将事件添加到对应的会话中
        # UoW并发安全: 每次创建独立UoW实例,避免asyncio.gather并发时db_session相互覆盖
        async with self._uow_factory() as uow:
            await uow.session.add_event(self._session_id, event)

    @classmethod
    async def _pop_event(cls, task: Task) -> Event:
        """从任务的输入流中获取事件信息"""
        # 1.从任务task中读取数据
        event_id, event_str = await task.input_stream.pop()
        if event_str is None:
            logger.warning("AgentTaskRunner received an empty message")
            return

        # 2.使用pydantic+type类型将字符串转换成事件
        event = TypeAdapter(Event).validate_json(event_str)
        event.id = event_id

        return event

    @staticmethod
    def _sanitize_filename(filename: str) -> str:
        """清理文件名特殊字符(已迁至DeliveryCoordinator.sanitize_filename)"""
        return _sanitize_filename_impl(filename)

    async def _sync_skill_scripts_to_sandbox(self) -> None:
        """增量同步技能脚本到沙箱(已迁至SandboxBootstrap)"""
        await self._bootstrap.sync_skill_scripts_to_sandbox()

    async def _build_local_skill_manifest(self) -> Dict[str, str]:
        """构建本地技能manifest(已迁至SandboxBootstrap)"""
        return await self._bootstrap.build_local_skill_manifest()

    async def _read_remote_skill_manifest(self) -> Dict[str, str]:
        """读取沙箱技能manifest(已迁至SandboxBootstrap)"""
        return await self._bootstrap.read_remote_skill_manifest()

    async def _write_remote_skill_manifest(self, manifest: Dict[str, str]) -> None:
        """写入沙箱技能manifest(已迁至SandboxBootstrap)"""
        await self._bootstrap.write_remote_skill_manifest(manifest)

    async def _sync_file_to_sandbox(self, file_id: str) -> Optional[File]:
        """根据文件id将文件从OSS下载并同步到沙箱(已迁至DeliveryCoordinator)"""
        return await self._delivery.sync_file_to_sandbox(file_id)

    async def _sync_message_attachments_to_sandbox(self, event: MessageEvent) -> None:
        """并发将用户上传的附件从OSS同步到沙箱(已迁至DeliveryCoordinator)"""
        await self._delivery.sync_message_attachments_to_sandbox(event)

    async def _build_message_image_parts(self, event: MessageEvent) -> List[AttachmentImage]:
        """为多模态主LLM构建用户图片附件(已迁至DeliveryCoordinator)"""
        return await self._delivery.build_message_image_parts(event)

    def _tag_turn_model(self, event: BaseEvent) -> None:
        """给本轮助手消息打模型标识（只增不改）

        Args:
            event: 运行期产出的事件
        """
        meta = getattr(self, "_turn_model_meta", None)
        if meta is None or not isinstance(event, MessageEvent) or event.role != "assistant":
            return
        event.model_id = meta.model_id
        event.model_name = meta.display_name
        event.model_scope = meta.scope.value

    async def _maybe_emit_vision_degrade_hint(
            self, task: Task, event: MessageEvent, images: List[AttachmentImage],
    ) -> None:
        """本轮模型无视觉能力但消息含图片时提示降级（46004）

        Args:
            task: 任务对象
            event: 用户消息事件
            images: 已构建的图片附件（为空表示未直发）
        """
        meta = getattr(self, "_turn_model_meta", None)
        if meta is None or getattr(meta, "supports_vision", True) or images:
            return
        has_image = any(
            is_supported_image(attachment.filename, attachment.mime_type)
            for attachment in event.attachments
        )
        if not has_image:
            return
        text = localized(
            "This model does not support image input. Images were skipped for this turn; "
            "switch to a vision-capable model if needed."
        )
        await self._put_and_add_event(task, ErrorEvent(
            error=text, error_code="46004", retryable=False, user_message=text,
        ))

    @classmethod
    def _get_stream_size(cls, f: BinaryIO) -> int:
        """获取文件流大小(已迁至delivery.get_stream_size)"""
        return _get_stream_size_impl(f)

    @staticmethod
    def _extract_deliverable_paths(step: Step) -> List[str]:
        """从步骤产出中提取交付物文件路径(已迁至delivery.extract_deliverable_paths)"""
        return _extract_deliverable_paths_impl(step)

    # ---------- 文件交付决策层(P1/P2/P4/P5,已迁至DeliveryCoordinator) ----------

    def _get_attachment_paths(self) -> set:
        """P5附件语义集合(已迁至DeliveryCoordinator)"""
        return self._delivery.get_attachment_paths()

    def _mark_attachment_path(self, filepath: str) -> None:
        """P5附件语义登记(已迁至DeliveryCoordinator)"""
        self._delivery.mark_attachment_path(filepath)

    async def _deliver_file(self, filepath: str, source: str, is_final: bool) -> Optional[File]:
        """文件交付统一入口(已迁至DeliveryCoordinator)"""
        return await self._delivery.deliver_file(filepath, source, is_final)

    async def _register_file_sync(self, filepath: str, source: str, is_final: bool) -> Optional[File]:
        """决策层登记(P1/P2): 元数据先行(已迁至DeliveryCoordinator)"""
        return await self._delivery.register_file_sync(filepath, source, is_final)

    async def _upsert_session_file(self, file: File) -> None:
        """按路径原子覆写文件记录(已迁至DeliveryCoordinator)"""
        await self._delivery.upsert_session_file(file)

    async def _emit_file_event(self, event: FileEvent) -> None:
        """推送文件状态事件到任务输出流(已迁至DeliveryCoordinator)"""
        await self._delivery.emit_file_event(event)

    async def _scan_incremental_deliverables(self) -> None:
        """P4渐进上传: 步骤边界增量扫描(已迁至DeliveryCoordinator)"""
        await self._delivery.scan_incremental_deliverables()

    def _spawn_file_sync_background(self, filepath: str) -> None:
        """file工具事件的OSS同步后台化(已迁至DeliveryCoordinator)"""
        self._delivery.spawn_file_sync_background(filepath)

    async def _sync_file_to_storage(
            self, filepath: str, max_retries: int = _FILE_SYNC_MAX_RETRIES,
    ) -> Optional[File]:
        """沙箱文件同步到OSS(已迁至DeliveryCoordinator)"""
        return await self._delivery.sync_file_to_storage(filepath, max_retries)

    async def _sync_message_attachments_to_storage(self, event: MessageEvent) -> None:
        """并发同步消息附件到OSS(已迁至DeliveryCoordinator)"""
        await self._delivery.sync_message_attachments_to_storage(event)

    async def _get_browser_screenshot(self) -> str:
        """获取浏览器截图并返回在线URL(已迁至MediaCoordinator)"""
        return await self._media.get_browser_screenshot()

    async def _upload_image_bytes_to_storage(self, data: bytes, ext: str = "png") -> str:
        """上传图片字节到文件存储(已迁至MediaCoordinator)"""
        return await self._media.upload_image_bytes_to_storage(data, ext)

    async def _extract_mcp_images(self, data: Any) -> tuple[Any, List[str]]:
        """剥离MCP结果图片base64并上传OSS(已迁至MediaCoordinator)"""
        return await self._media.extract_mcp_images(data)

    def _should_take_screenshot(self, function_name: str) -> bool:
        """浏览器截图分级节流判定(已迁至MediaCoordinator)"""
        return self._media.should_take_screenshot(function_name)

    @staticmethod
    def _extract_browser_op_summary(event: ToolEvent) -> str:
        """浏览器操作结果摘要(已迁至media.extract_browser_op_summary)"""
        return _extract_browser_op_summary_impl(event)

    async def _read_file_content_with_protection(self, filepath: str) -> str:
        """读取沙箱文件内容并应用SSE载荷保护(已迁至DeliveryCoordinator)"""
        return await self._delivery.read_file_content_with_protection(filepath)

    async def _handle_sandbox_scan_event(self, event: SandboxScanEvent) -> None:
        """处理沙箱扫描事件: 并发同步交付物(已迁至DeliveryCoordinator)"""
        await self._delivery.handle_sandbox_scan_event(event)

    async def _handle_tool_event(self, event: ToolEvent) -> None:
        """额外处理工具事件,补全前端可消费内容(已迁至ToolEventPresenter)"""
        await ToolEventPresenter(self).present(event)

    async def _check_stop_requested(self) -> bool:
        """跨副本停止感知(节流,已迁至CancellationCoordinator)"""
        return await self._cancellation.check_stop_requested()

    async def _is_genuine_cancellation(self, task: Task) -> bool:
        """取消来源分类(已迁至CancellationCoordinator)"""
        return await self._cancellation.is_genuine_cancellation(task)

    async def _handle_task_cancellation(
            self, task: Task, cancel_exc_info=None,
    ) -> None:
        """任务取消兜底收尾(已迁至CancellationCoordinator)"""
        await self._cancellation.handle_task_cancellation(task, cancel_exc_info)

    async def _run_flow(self, message: Message) -> AsyncGenerator[BaseEvent, None]:
        """根据消息对象运行PlannerReActFlow(事件泵已迁至FlowEventPump)"""
        async for event in FlowEventPump(self).run(message):
            yield event

    async def _poll_shell_console(
            self,
            tool_call_id: str,
            shell_session_id: str,
            queue: asyncio.Queue,
    ) -> None:
        """后台轮询Shell输出(已迁至flow_event_pump.poll_shell_console)"""
        await poll_shell_console(
            self, tool_call_id, shell_session_id, queue, _SHELL_POLL_INTERVAL_SECONDS,
        )

    async def _emit_degraded_summary(self, task: Task, error: str) -> None:
        """LLM失败降级总结(已迁至SessionLifecycleGuard)"""
        await self._lifecycle.emit_degraded_summary(task, error)

    async def _cleanup_tools(self) -> None:
        """清理MCP/A2A工具资源(已迁至SandboxBootstrap)"""
        await self._bootstrap.cleanup_tools()

    async def invoke(self, task: Task) -> None:
        """根据传递的任务处理agent消息队列并运行agent流

        Args:
            task: 任务对象
        """
        # Phase 0可观测性: 任务级usage上报作用域。
        # ContextVar随本asyncio Task传播,内部所有LLM调用(planner/react/summarize/classify)
        # 的供应商侧真实usage(含前缀缓存命中token与TTFT)自动汇入会话指标,LLM协议零改动。
        # getattr防御: 部分单测绕过__init__构造实例(无_metrics),此时上报静默降级。
        # U7: bot_budget 作为额外sink接收同一批供应商side真实用量(tokens/成本)。
        bot_budget = getattr(getattr(self, "_flow", None), "_bot_budget", None)
        accumulator = getattr(self, "_turn_usage_accumulator", None)
        credit_accumulator = getattr(self, "_credit_accumulator", None)
        sinks = []
        if bot_budget is not None:
            sinks.append(bot_budget.record_usage)
        if accumulator is not None:
            sinks.append(accumulator.record)
        if credit_accumulator is not None:
            sinks.append(credit_accumulator.record)

        def _usage_sink(stats) -> None:
            for sink in sinks:
                sink(stats)

        started = time.monotonic()
        success = True
        error_code = None
        try:
            with llm_usage_scope(
                    getattr(self, "_metrics", None),
                    extra_sink=_usage_sink if sinks else None,
            ):
                error_code = await self._invoke_inner(task)
                success = error_code is None
        except BaseException as e:
            success = False
            error_code = type(e).__name__[:64]
            raise
        finally:
            if accumulator is not None:
                await accumulator.flush(
                    success=success,
                    error_code=error_code,
                    latency_ms=int((time.monotonic() - started) * 1000),
                )
            if credit_accumulator is not None:
                await credit_accumulator.flush(
                    success=success,
                    error_code=error_code,
                    latency_ms=int((time.monotonic() - started) * 1000),
                )

    async def _invoke_inner(self, task: Task) -> Optional[str]:
        """执行任务，向用量审计返回已转成错误事件的异常类型"""
        try:
            # 0.记录当前任务实例: file事件推送与Worker任务携带输出流使用
            self._task = task

            # 1.重置Shell输出计数器，防止续接会话时旧状态导致输出截断
            self._shell_console_sent_count.clear()

            # 2.启动心跳: 重置无事件超时计时器+前端"准备运行环境"反馈
            # (SessionLifecycleGuard; 心跳失败不阻断任务执行)
            await self._lifecycle.send_startup_heartbeat(task)

            # 2.5 绑定长任务进度发布器(方案C): 30s进度心跳防300s硬超时误杀
            self._lifecycle.bind_shell_progress_publisher(task)

            # 3.运行时准备: ensure_sandbox+技能脚本增量同步+A2A/MCP初始化
            # (SandboxBootstrap; 含启动各阶段耗时埋点)
            await self._bootstrap.prepare_runtime()

            # 4.循环读取任务中的输入消息队列
            while not await task.input_stream.is_empty():
                event = await self._pop_event(task)
                message = ""

                # 4.判断事件类型是否为消息事件，如果是则处理消息并将附件同步到沙箱中
                if isinstance(event, MessageEvent):
                    message = event.message or ""
                    # P5交付语义: 记录本轮用户消息,供交付过滤做编程/可视化意图判定
                    self._user_message_text = message
                    await self._sync_message_attachments_to_sandbox(event)
                    logger.info(f"AgentTaskRunner received a new message: {message[:50]}...")

                # 5.将消息事件转换为消息对象
                #    附件路径附带OSS地址,供多模态等URL类MCP工具直接使用(见_attachment_prompt_ref)
                #    图片附件压缩为data URL直发多模态LLM(非多模态LLM时images为空,纯文本路径不变)
                images = await self._build_message_image_parts(event)
                await self._maybe_emit_vision_degrade_hint(task, event, images)
                message_obj = Message(
                    message=message,
                    attachments=[
                        _attachment_prompt_ref(attachment)
                        for attachment in event.attachments
                    ],
                    images=images,
                )

                # 6.传递消息对象并运行PlannerReActFlow
                async for event in self._run_flow(message_obj):
                    # 6.5 本轮模型标识(只增不改): 仅消息级模型选择生效时填充
                    self._tag_turn_model(event)
                    # 7.将得到的事件添加到消息队列中
                    await self._put_and_add_event(task, event)

                    # 8-10.事件落库侧效应: 标题更新/is_final写库+未读计数/
                    # WaitEvent状态置位(SessionLifecycleGuard;True=等待用户,终止本轮)
                    if await self._lifecycle.persist_event_side_effects(task, event):
                        return

                    # 11.若输入队列有新消息等待处理，中断当前flow事件流以回到外层循环处理下一条消息
                    if not await task.input_stream.is_empty():
                        break

            # 12.更新会话状态为已完成
            async with self._uow_factory() as uow:
                await uow.session.update_status(self._session_id, SessionStatus.COMPLETED)
            return None
        except asyncio.CancelledError:
            # 13.任务被取消: 处理逻辑移交独立Task并以shield保护(生产cb362859实锤加固)。
            # 取消泄漏场景下处理器自身的await可能被二次取消,裸奔的处理器在首个await
            # 即被击穿,连兜底ErrorEvent都无法写出→全链路静默无响应。
            # shield保护后: 外层立即重抛保持取消语义,内层任务在事件循环中继续完成
            # 分类/清理/终止事件写入/状态收敛(毫秒级),捕获的取消堆栈随之落日志。
            cancel_exc_info = sys.exc_info()
            handler_task = asyncio.create_task(
                self._handle_task_cancellation(task, cancel_exc_info)
            )
            try:
                await asyncio.shield(handler_task)
            except asyncio.CancelledError:
                logger.warning(
                    f"Session [{self._session_id}] cancellation handling interrupted twice, "
                    f"termination event write handed off to background task for fallback completion"
                )
            raise
        except Exception as e:
            logger.exception(f"AgentTaskRunner run failed: {str(e)}")
            await self._emit_degraded_summary(task, str(e))
            await self._put_and_add_event(task, ErrorEvent(error=f"AgentTaskRunner出错: {str(e)}"))
            async with self._uow_factory() as uow:
                await uow.session.update_status(self._session_id, SessionStatus.COMPLETED)
            return type(e).__name__[:64]
        except BaseException as e:
            # 修复: 捕获GeneratorExit等非Exception的BaseException,防止后台任务静默死亡。
            # GeneratorExit通常由async generator被GC/aclose触发(如LLM流式响应中断),
            # 不被except Exception捕获,导致会话状态停留在中间状态(RUNNING/WAITING)形成僵尸会话。
            # 处理策略: 与CancelledError一致 — 降级交付 + 状态兜底 + 重新抛出(允许上层感知)。
            logger.error(
                f"AgentTaskRunner interrupted by {type(e).__name__}: {e}",
                exc_info=True,
            )
            await self._emit_degraded_summary(task, f"任务被{type(e).__name__}中断")
            await self._put_and_add_event(
                task, ErrorEvent(error=f"任务执行被中断({type(e).__name__}),请重试")
            )
            # WAITING状态(已被WaitEvent设置)保持不变,等待用户回复;其余状态更新为COMPLETED
            try:
                async with self._uow_factory() as uow:
                    session = await uow.session.get_by_id(self._session_id)
                    if session and session.status != SessionStatus.WAITING:
                        await uow.session.update_status(
                            self._session_id, SessionStatus.COMPLETED
                        )
            except Exception as status_err:
                logger.warning(
                    f"Session [{self._session_id}] status fallback failed after {type(e).__name__}: {status_err}"
                )
            raise
        finally:
            # 14.在同一个asyncio Task上下文中清理MCP/A2A工具资源
            # 这是关键：streamablehttp_client内部使用anyio.create_task_group()，
            # 要求在同一个Task中进入和退出cancel scope，
            # 所以必须在invoke()的finally块（即初始化MCP的同一个Task）中清理
            await self._cleanup_tools()
            # M3可选档: 会话终局记忆/技能自动提取(默认关+频控+全降级,
            # fire-and-forget后台任务不阻塞会话收尾)
            self._maybe_extract_memories()
            # 可观测性: 会话结束指标快照输出+Redis持久化(已迁至SessionLifecycleGuard)
            await self._lifecycle.emit_metrics_snapshot()

    def _maybe_extract_memories(self) -> None:
        """M3终局记忆提取入口(已迁至SessionLifecycleGuard)"""
        self._lifecycle.extract_memories()

    def _schedule_skill_usage_persist(self, skill_name: str, matched_query: str, tool_success: bool) -> None:
        """C4效果回流: 技能使用记录落库(fire-and-forget, 失败仅告警不阻断会话)"""
        async def _persist() -> None:
            try:
                from app.domain.skills.models.skill_usage import SkillUsage

                async with self._uow_factory() as uow:
                    # 统一技能ID关联: 优先用户个人技能, 回退系统技能; 失败不阻断
                    skill_id = ""
                    version_id = ""
                    try:
                        record = await uow.skill_catalog.get_by_name(
                            skill_name, owner_user_id=self._user_id or "", include_content=False,
                        )
                        if record is None:
                            record = await uow.skill_catalog.get_by_name(
                                skill_name, owner_user_id="", include_content=False,
                            )
                        if record is not None:
                            skill_id = record.id
                            version_id = record.current_version_id or ""
                    except Exception as e:
                        # ID补全失败不影响使用记录落库(仅缺失关联字段)
                        logger.debug(f"Failed to complete ID for skill [{skill_name}], saving usage record with fallback: {e}")
                    await uow.skill_usage.save(SkillUsage(
                        skill_name=skill_name,
                        skill_id=skill_id,
                        version_id=version_id,
                        session_id=self._session_id,
                        user_id=self._user_id or "",
                        matched_query=matched_query,
                        tool_success=tool_success,
                    ))
            except Exception as e:
                logger.warning(f"Failed to persist skill usage record (non-blocking): skill={skill_name}, error={e}")

        try:
            asyncio.get_running_loop().create_task(_persist())
        except RuntimeError:
            pass  # 无运行循环(测试场景)静默跳过

    async def destroy(self) -> None:
        """销毁任务运行器并释放资源"""
        # 1.清除沙箱
        logger.info("Starting cleanup of AgentTaskRunner resources")
        if self._sandbox:
            logger.info("Destroying sandbox environment in AgentTaskRunner")
            await self._sandbox.destroy()

        # 2.取消所有后台异步任务,防止服务关闭后仍有孤儿任务在运行
        # 放在 _cleanup_tools 之前,避免MCP/A2A连接提前关闭导致回调通知失败
        await self.cancel_background_tasks()

        # 3.清除mcp和a2a工具（幂等操作，如果invoke()中已清理则不会重复执行）
        await self._cleanup_tools()

    async def cleanup_browser(self) -> None:
        """清理浏览器状态(导航到空白页,释放当前页面资源)

        停止会话时调用，防止续接会话时残留上个会话的页面状态。
        异常不抛出(仅记录警告)，确保不影响主流程的会话停止。
        """
        # getattr防御: 部分单测绕过__init__构造实例(无_browser),与绑定发布器同模式
        browser = getattr(self, "_browser", None)
        if not browser:
            return
        try:
            await browser.navigate("about:blank")
            logger.info(f"Session [{self._session_id}] browser state cleaned up successfully (navigated to about:blank)")
        except Exception as e:
            logger.warning(f"Session [{self._session_id}] browser state cleanup failed (non-blocking): {e}")

    async def cancel_background_tasks(self) -> None:
        """取消所有后台异步任务(会话停止时调用)

        委托给 PlannerReActFlow.cancel_background_tasks 取消 shell_execute(async_mode=true)
        启动的后台命令,防止任务运行器实例销毁后仍有孤儿任务在运行。
        异常不抛出(仅记录警告),确保不影响主流程的会话停止。
        """
        # getattr防御: 部分单测绕过__init__构造实例(无_flow),与绑定发布器同模式
        flow = getattr(self, "_flow", None)
        if not flow:
            return
        try:
            await flow.cancel_background_tasks()
        except Exception as e:
            logger.warning(f"Session [{self._session_id}] failed to cancel background async tasks (non-blocking): {e}")

    async def on_done(self, task: Task) -> None:
        """任务结束时执行的回调函数

        Args:
            task: 任务对象
        """
        logger.info("AgentTaskRunner task execution finished")