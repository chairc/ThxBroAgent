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

"""Planner→ReAct→Summarize 流程。

以状态机方式编排规划、执行、计划更新与总结阶段，并处理预算、等待与完成核对；
轮次准备、上下文注入、任务状态与总结交付由同目录 Mixin 承载。
"""
import logging
import time
from typing import AsyncGenerator, Awaitable, Callable, List, Optional, TYPE_CHECKING

from app.domain.ports.integration.browser import Browser
from app.domain.ports.llm.json_parser import JSONParser
from app.domain.ports.llm.llm import LLM
from app.domain.ports.sandbox.sandbox import Sandbox
from app.domain.ports.search.search import ContentFetcher, SearchEngine
from app.domain.ports.task.callback import TaskCallbackManager
from app.domain.ports.storage.uow import IUnitOfWork
from app.domain.app_config.models.app_config import AgentConfig, DeepResearchConfig, ToolExecutionConfig
from app.domain.sessions.models.event import (
    BaseEvent,
    DoneEvent,
    ErrorEvent,
    PlanEvent,
    PlanEventStatus,
    SkillEvent,
)
from app.domain.sessions.models.message import Message
from app.domain.sessions.models.plan import ExecutionStatus, Plan
from app.domain.agents.language import status_text
from app.domain.agents.delivery.failure_guidance import apply_guidance
from app.domain.experiments.experiment_resolver import ExperimentResolver
from app.domain.agents.tools.a2a import A2ATool
from app.domain.agents.tools.browser import BrowserTool
from app.domain.agents.tools.budget_tracker import ToolBudgetTracker
from app.domain.agents.tools.file import FileTool
from app.domain.agents.tools.drive import DriveTool
from app.domain.agents.tools.knowledge import KnowledgeTool
from app.domain.agents.tools.local_shell import LocalShellTool
from app.domain.agents.tools.session_recall import SessionRecallTool
from app.domain.agents.tools.user_memory import UserMemoryTool
from app.domain.agents.tools.mcp import MCPTool
from app.domain.agents.tools.message import MessageTool
from app.domain.agents.tools.pack_registry import ToolPackRegistry
from app.domain.agents.tools.result_recall import ResultRecallTool
from app.domain.agents.tools.search import SearchTool
from app.domain.agents.tools.shell import ShellTool
from app.domain.agents.tools.skill import SkillTool
from app.domain.agents.tools.worker_delegate import WorkerDelegateTool
from app.domain.agents.tools.task_callback import TaskCallbackTool
from app.domain.observability import MetricsCollector
from app.domain.skills.services.skill_service import SkillService
from app.domain.skills.cache.prompt_cache import SkillsPromptCache
from app.domain.files.services.presentation import FilePresentationService
from app.domain.agents.core.token_counter import TokenCounter
from app.domain.agents.orchestration.base_flow import BaseFlow, FlowStatus
from app.domain.agents.orchestration.planner_agent import PlannerAgent
from app.domain.agents.orchestration.react_agent import ReActAgent
from app.domain.agents.orchestration.planner_react_flow_constants import (  # noqa: F401 兼容既有再导出
    _DEFAULT_FILE_PRESENTATION,
    _DELIVERABLE_REQUIRED_TASK_TYPES,
    _DELIVERABLE_RETRY_MAX,
    _FILE_PRESENTATION_CONFIG,
    _HISTORY_SUMMARY_END_MARKER,
    _HISTORY_SUMMARY_MARKER,
    _MAX_DELIVERABLE_FILES,
    _MAX_HYDRATE_DIALOG_MESSAGES,
    _MAX_INJECT_LENGTH,
    _MAX_OSS_KEY_DISPLAY,
    _NON_RETRYABLE_ERROR_MARKER,
    _ROUND_SCOPE_KEY_PREFIX,
    _ROUND_SCOPE_TTL_SECONDS,
    _SANDBOX_SCAN_MAX_FILES,
    _TOPIC_SHIFT_PROMPT_EN,
    _TOPIC_SHIFT_PROMPT_ZH,
    _TOPIC_SHIFT_TIMEOUT,
    _VERIFICATION_FAILURE_DISPLAY_LIMIT,
    _VERIFICATION_RETRY_MAX,
)
from app.domain.agents.orchestration.planner_react_flow_context import PlannerFlowContextMixin
from app.domain.agents.orchestration.planner_react_flow_phases import PlannerFlowPhaseMixin
from app.domain.agents.orchestration.planner_react_flow_skills import PlannerFlowSkillMixin
from app.domain.agents.orchestration.planner_react_flow_state import PlannerFlowStateMixin
from app.domain.agents.orchestration.planner_react_flow_summary import PlannerFlowSummaryMixin

if TYPE_CHECKING:
    from app.domain.ports.search.search_cache import ISearchCache
    from app.domain.ports.storage.tool_cache import IToolResultCache
    from app.domain.ports.storage.idempotent_tool_registry import IIdempotentToolRegistry
    from app.domain.ports.storage.session_prompt_cache import ISessionPromptCache
    from app.domain.ports.task.async_handle_registry import IAsyncHandleRegistry
    from app.domain.ports.media.image_compressor import IImageCompressor
    from app.domain.agents.tools.tool_result_archiver import ToolResultArchiver
    from app.domain.sessions.context.store import ContextStore
    from app.domain.agents.tools.tool_approval import ToolApprovalGate
    from app.domain.agents.runtime.watchdog_service import WatchdogService
    from app.domain.agents.tools.skill_authoring import SkillAuthoringTool

logger = logging.getLogger(__name__)


class PlannerReActFlow(
    PlannerFlowContextMixin,
    PlannerFlowSkillMixin,
    PlannerFlowStateMixin,
    PlannerFlowPhaseMixin,
    PlannerFlowSummaryMixin,
    BaseFlow,
):

    _startup_t0: Optional[float] = None

    _startup_plan_logged: bool = False

    _working_language: Optional[str] = None



    def _language(self) -> Optional[str]:
        """当前轮工作语言：计划语言优先，回退入口判定

        Returns:
            工作语言；开关关闭或均未判定时为 ``None``（文案回退中文）
        """
        plan_language = (getattr(self, "plan", None).language if getattr(self, "plan", None) else "") or ""
        return plan_language or self._working_language

    def _refresh_skills_prompt(self, language: str) -> None:
        """按本轮工作语言刷新技能索引的“最近使用”块

        技能索引在构造期按中文拼接到规划/执行 Agent 的系统提示词；语言包切换时
        会重建系统提示词，需同步携带本地化后的技能索引，避免索引丢失。

        Args:
            language: 本轮工作语言（非 ``None``，开关关闭时调用方跳过）
        """
        skills_prompt = SkillsPromptCache.get_prompt(
            session_id=self._session_id, language=language,
        )
        if not skills_prompt:
            return
        for agent in (self.planner, self.react):
            agent._skills_prompt = skills_prompt
            # 强制下一次切换提示词包时重新拼接，带上本地化后的技能索引
            agent._prompt_language = None

    def __init__(
            self,
            uow_factory: Callable[[], IUnitOfWork],
            llm: LLM,
            agent_config: AgentConfig,
            session_id: str,
            json_parser: JSONParser,
            browser: Browser,
            sandbox: Sandbox,
            search_engine: SearchEngine,
            mcp_tool: MCPTool,
            a2a_tool: A2ATool,
            skill_tool: SkillTool,
            skill_service: SkillService,
            content_fetcher: Optional[ContentFetcher] = None,
            search_cache: Optional["ISearchCache"] = None,
            deep_research_config: Optional[DeepResearchConfig] = None,
            token_counter: Optional[TokenCounter] = None,
            context_window: int = 64000,
            planner_llm: Optional[LLM] = None,  # PlanAgent轻量化: 规划Agent专用LLM(可选)
            fast_llm: Optional[LLM] = None,  # E1快慢分级: 轻量任务快档LLM(可选,任务分类优先,回退planner)
            tool_cache: Optional["IToolResultCache"] = None,  # 工具结果缓存(可选)
            tool_execution_config: Optional[ToolExecutionConfig] = None,  # 工具并行执行配置(可选)
            idempotent_registry: Optional["IIdempotentToolRegistry"] = None,  # 幂等工具调用去重注册表(可选)
            metrics_collector: Optional[MetricsCollector] = None,  # 可观测性指标收集器(可选)
            callback_manager: Optional[TaskCallbackManager] = None,  # 异步任务回调管理器(可选)
            file_presentation: Optional[FilePresentationService] = None,  # 文件展示策略服务(可选,默认FilePresentationService())
            prompt_cache: Optional["ISessionPromptCache"] = None,  # 会话级提示词缓存(可选,L1内存+L2 Redis)
            knowledge_tool: Optional[KnowledgeTool] = None,  # 知识库工具(可选,用户无启用库时为None)
            drive_tool: Optional["DriveTool"] = None,  # 文件库工具(可选,开关关闭时为None)
            session_recall_tool: Optional["SessionRecallTool"] = None,  # 跨会话召回工具(可选,服务未注入时为None)
            local_shell_tool: Optional["LocalShellTool"] = None,  # 本地节点Shell工具(可选,节点离线时为None)
            prefer_local: bool = False,  # S4本机任务会话: 执行面提示按目标环境强化(可选)
            client_origin: str = "web",  # 会话客户端来源(BJ: 离线时桌面来源注入降级提示)
            user_memory_tool: Optional["UserMemoryTool"] = None,  # 用户长期记忆工具(可选,L2)
            skill_authoring_tool: Optional["SkillAuthoringTool"] = None,  # 技能沉淀工具(可选)
            selected_skills: Optional[list] = None,  # 本轮 / 选择的技能(仅本轮注入)
            worker_delegate_tool: Optional["WorkerDelegateTool"] = None,  # S1 Worker委派工具(可选,None时不注册零行为变化)
            tool_result_archiver: Optional["ToolResultArchiver"] = None,  # 超长结果外置归档器(可选,None时纯截断)
            context_store: Optional["ContextStore"] = None,  # E4溢出句柄登记处(可选,None时归档引用退化为纯路径)
            tool_approval_gate: Optional["ToolApprovalGate"] = None,  # Q3工具审批门禁(可选,None时零行为变化)
            watchdog: Optional["WatchdogService"] = None,  # Q1进展监督器(可选,None时零监督开销)
            async_handle_registry: Optional["IAsyncHandleRegistry"] = None,  # E3异步句柄注册表(可选,None时task_wait保持阻塞等待)
            async_completion_notifier=None,  # E3进程内完成回流通知器(可选,Shell asyncio降级路径完成回流唤醒)
            bot_persona: Optional[str] = None,  # U2 Bot 固定人设块(None时提示词零变化)
            bot_tool_policy=None,  # U2 Bot 工具策略(None时工具列表零变化)
            bot_budget=None,  # U7 Bot token/成本预算追踪器(None时零行为变化)
            image_compressor: Optional["IImageCompressor"] = None,  # 图片压缩器(组合根注入,供view_image使用)
    ) -> None:
        """构造函数，完成规划与执行流的初始化"""
        self._uow_factory = uow_factory
        self._session_id = session_id
        self.status = FlowStatus.IDLE
        self.plan: Optional[Plan] = None
        self._skill_service = skill_service
        self._sandbox = sandbox  # 批次45 保存沙箱引用供 SUMMARIZING 阶段主动扫描交付物
        self._mcp_tool = mcp_tool  # 保存引用用于延迟注入MCP摘要
        self._a2a_tool = a2a_tool  # 保存引用用于延迟注入A2A能力摘要
        self._knowledge_tool = knowledge_tool  # 保存引用用于延迟注入知识库能力摘要
        self._image_compressor = image_compressor  # 图片压缩能力(供view_image注入)
        # 批次45 附件门禁状态(0附件时回退EXECUTING追加生成步骤)
        self._deliverable_retry_count: int = 0  # 门禁已触发次数(上限_DELIVERABLE_RETRY_MAX防死循环)
        # Q2交付验证环: 判据核验修复次数(上限_VERIFICATION_RETRY_MAX,超限降级交付)
        self._verification_retry_count: int = 0
        # U4阶段切换压缩: 每轮只压缩/重建一次状态块(开关关闭时不生效)
        self._phase_switch_compressed: bool = False
        # U5任务工作笔记: 已注入的提示块(逐轮替换) / 本轮已落库的阶段 / 轮次
        self._task_notes_block: str = ""
        self._task_notes_written_phase: str = ""
        self._task_notes_round: int = 0
        # Q1进展监督: 监督器引用(None时零开销) + 最近工具调用轨迹(供规则层R2)
        self._watchdog = watchdog
        self._recent_tool_calls: List[tuple] = []
        self._force_plan_update = False  # Q1二级介入: 本步后强制走一次计划更新
        self._current_task_type: str = "general"  # 当前任务类型(invoke入口由classify_with_llm设置)
        self._mcp_summary_text = ""  # 已注入MCP摘要文本(后台补装后工具集增长时重注入)
        self._a2a_hint_injected = False  # A2A能力摘要是否已注入Planner系统提示
        self._knowledge_hint_injected = False  # 知识库能力摘要是否已注入Planner系统提示
        self._memory_snapshot_injected = False  # 用户记忆冻结快照是否已注入Planner系统提示
        self._skill_index_injected = False  # 个人技能索引是否已注入Planner系统提示
        # 本轮 / 选择的技能: 仅代表本轮使用, 不安装/不执行脚本
        self._selected_skills = selected_skills or []
        self._selected_skills_injected = False
        # S1 Coordinator-Worker: Worker委派工具引用(按需注册进ReAct工具列表;
        # None时工具列表零变化,进度发布器绑定时判空跳过)
        self._worker_delegate_tool = worker_delegate_tool
        self._local_env_hint_injected = False  # 本地执行面动态提示是否已注入Planner系统提示
        self._metrics_collector = metrics_collector  # 可观测性: 用于流程级埋点(步骤计数等)
        self._callback_manager = callback_manager  # 异步任务回调管理器
        self._shell_tool: Optional[ShellTool] = None  # ShellTool引用,stop_session时用于取消后台任务
        # 文件展示策略服务(集中化交付物过滤规则+交付前校验清单)
        # None时使用默认配置实例,保证向后兼容
        self._file_presentation = file_presentation if file_presentation is not None else FilePresentationService()
        # Batch 40 / 方向4: 保存 LLM 引用(供 classify_with_llm 异步分类使用)
        self._llm = llm
        # Q2交付验证环: 保存配置引用(delivery_verification_enabled开关判定;
        # E2E实锤1a86af4引入引用未赋值,自第三轮起会话在判据核验段必炸降级)
        self._agent_config = agent_config
        # 技能提炼模式(off/manual不触发自动判定, 仅auto在SUMMARIZING阶段调用轻量LLM)
        self._skill_extraction_mode = agent_config.skill_extraction_mode

        # 工具调用预算会话级追踪器(project_memory硬约束: search_web=8/deep_research=2/browser_navigate=10)
        # 会话级共享实例: 所有工具共用一份计数,新用户消息时由 invoke() 重置
        # 设计原则: 不侵入BaseAgent.invoke(保持核心循环精简),reset 时机由 Flow 控制
        # Batch 39 / 方向2: 支持通过 AgentConfig.tool_budgets 外置配置覆盖默认预算
        # Batch 40 / 方向2: 集成 ExperimentResolver 支持 A/B 实验分组
        budget_tracker = ToolBudgetTracker(budgets=agent_config.tool_budgets or None)
        self._experiment_resolver = ExperimentResolver()
        self._experiment_group: str = "default"

        # ============================================================
        # 【search_web 恢复注册 2026-11-06(CA轮)】
        # 下线背景(2026-09-15): 网络检索曾改由浏览器百度承载。
        # 恢复动机(生产对标实证): 同模型下 WorkBuddy 用原生 WebSearch
        # 1次调用/主题约3分钟完成同任务;浏览器逐页检索路径会话
        # 6ef35075/7a06abcb/d701df34 每主题耗费10+次调用,检索段
        # 耗时2-4分钟——原生搜索工具是执行效率的最大单项差距。
        # 提示词已同步翻转(search_web优先,浏览器降级); deep_research
        # 维持下线(重型工具,恢复另评估)。
        # ============================================================
        # 实例化共享的SearchTool（复用缓存/去重/fetch能力）
        # 传入session_id实现搜索缓存会话级隔离,防止跨用户隐私泄露
        search_tool = SearchTool(
            search_engine=search_engine,
            content_fetcher=content_fetcher,
            cache=search_cache,
            budget_tracker=budget_tracker,
            session_id=session_id,
        )
        # DeepResearchTool 维持停用(2026-09-15 下线决策;恢复需另行评估并补工具注册与提示词)

        # ShellTool注入callback_manager支持async_mode;TaskCallbackTool提供task_wait能力
        # E3: 注册表注入后,P11异步启动绑定会话、task_wait对未完成任务挂起(ASYNC_WAITING)
        shell_tool = ShellTool(
            sandbox=sandbox,
            callback_manager=callback_manager,
            async_handle_registry=async_handle_registry,
            agent_session_id=session_id,
            async_completion_notifier=async_completion_notifier,
        )
        self._shell_tool = shell_tool
        task_callback_tool = TaskCallbackTool(
            callback_manager=callback_manager,
            async_handle_registry=async_handle_registry,
        )
        # 方案C: 持有引用供bind_shell_progress_publisher统一绑定心跳发布器
        self._task_callback_tool = task_callback_tool
        # 心跳发布器引用(任务启动时由Runner绑定): ShellTool/TaskCallbackTool之外,
        # 亦供SUMMARIZING阶段summarize慢速LLM调用周期心跳(会话9843490e实锤防御)
        self._progress_publisher: Optional[Callable[[str], Awaitable[None]]] = None
        # S3插件描述符: 装配经ToolPackRegistry注册(注册顺序=装配顺序,与原手工
        # 列表逐项等价,行为零变化);工具协议与执行器零改动(描述符仅注册层元数据)
        pack_registry = ToolPackRegistry()
        pack_registry.register("file", FileTool(
            sandbox=sandbox, image_compressor=image_compressor,
        ))
        pack_registry.register("shell", shell_tool)
        pack_registry.register("browser", BrowserTool(browser=browser, budget_tracker=budget_tracker))
        pack_registry.register("search", search_tool)  # 【search_web 恢复注册 CA轮】见上方注释块
        # pack_registry.register("deep_research", ...) # 【deep_research 维持下线】见上方注释块
        pack_registry.register("message", MessageTool())
        pack_registry.register("mcp", mcp_tool)
        pack_registry.register("a2a", a2a_tool)
        pack_registry.register("skill", skill_tool)
        pack_registry.register("task_callback", task_callback_tool)
        # 知识库工具按需注册: 用户无启用库时为None, 工具列表与提示词零变化
        if knowledge_tool is not None:
            pack_registry.register("knowledge", knowledge_tool)
        # 文件库工具按需注册: 开关关闭时为None, 工具列表零变化
        if drive_tool is not None:
            pack_registry.register("drive", drive_tool)
        # 跨会话召回工具按需注册: 服务未注入时为None(工具列表零变化)
        if session_recall_tool is not None:
            pack_registry.register("session_recall", session_recall_tool)
        # 本地节点Shell工具按需注册: 用户桌面连接器离线时为None(工具列表零变化)
        if local_shell_tool is not None:
            pack_registry.register("local_shell", local_shell_tool)
            self._local_shell_tool = local_shell_tool  # invoke()执行面动态提示用
        else:
            self._local_shell_tool = None
        # S4本机任务路由: invoke()执行面提示按目标环境分叉(强化/降级说明)
        self._prefer_local = prefer_local
        # BJ: 会话客户端来源(离线时桌面来源注入降级提示, 非法值兜底web)
        self._client_origin = client_origin if client_origin == "desktop" else "web"
        # 用户长期记忆工具按需注册(L2): 会话级实例绑定user_id
        if user_memory_tool is not None:
            pack_registry.register("user_memory", user_memory_tool)
            self._user_memory_tool = user_memory_tool  # invoke()冻结快照注入用
        else:
            self._user_memory_tool = None
        # 技能沉淀工具按需注册: 会话级实例绑定用户
        if skill_authoring_tool is not None:
            pack_registry.register("skill_authoring", skill_authoring_tool)
            self._skill_authoring_tool = skill_authoring_tool  # invoke()索引注入用
        else:
            self._skill_authoring_tool = None
        # S1 Coordinator-Worker: Worker委派工具按需注册(注入时启用,对齐
        # knowledge/session_recall按需注册惯例;None时工具列表零变化)
        if worker_delegate_tool is not None:
            pack_registry.register("worker", worker_delegate_tool)
        # E4溢出结果召回工具按需注册: 登记处注入时启用(超长工具结果句柄化召回),
        # 未注入时工具列表零变化(对齐knowledge/session_recall按需注册惯例)
        if context_store is not None:
            pack_registry.register("result_recall", ResultRecallTool(
                sandbox=sandbox, context_store=context_store, session_id=session_id,
            ))
        # U7 工具加载模式: 默认 full(逐项不裁剪); 按组模式下过滤为空会回退 full
        pack_registry.apply_loading_policy()
        # 注册完成即装配(注册顺序=装配顺序,S3描述符化后与原手工列表等价)
        tools = pack_registry.tools
        # U2 Bot 工具策略: 仅在 Bot 会话下套代理,普通会话保持原始列表
        if bot_tool_policy is not None:
            from app.domain.bots.policy.tool_policy import bind_tool_policy
            tools = bind_tool_policy(tools, bot_tool_policy)
        # 保存 budget_tracker 引用,invoke() 入口重置(新用户消息触发)
        self._budget_tracker = budget_tracker
        # U7 Bot 预算（token/成本）：与工具调用次数预算相互独立
        self._bot_budget = bot_budget
        # Batch 40 / 方向3: shell 调用画像器引用(从 ReActAgent 获取,供 snapshot 合并)
        self._shell_profiler = None  # 将在 ReActAgent 构造后赋值
        # Batch 30: 条件化计划更新 — 连续跳过计数器,invoke()入口重置
        self._consecutive_skipped_updates = 0
        self._force_plan_update = False

        # 两阶段工具加载: Planner排除MCP完整schema(降token), ReAct保留完整schema(供调用)
        # MCP摘要将在invoke()中延迟注入Planner系统提示(需等MCP initialize完成后才有工具列表)
        planner_tools = [t for t in tools if t.name != "mcp"]

        skills_prompt = SkillsPromptCache.get_prompt(session_id=session_id)
        # PlanAgent轻量化: 规划Agent使用专用轻量化LLM(若配置),否则降级到共享llm
        # PlannerAgent仅做JSON规划输出,无需thinking=high,降级到flash+disabled可节省70%+ token成本
        effective_planner_llm = planner_llm if planner_llm is not None else llm
        if planner_llm is not None:
            logger.info(f"PlannerAgent using dedicated LLM (session [{session_id}]), falling back to lightweight model")
        # 保存轻量LLM引用,供classify_with_llm等简单判断复用(避免用主LLM thinking=high浪费~20s)
        self._planner_llm = effective_planner_llm
        # E1快慢分级: 快档LLM(可选),任务分类等小输出调用优先;未配置时回退轻量规划档
        self._fast_llm = fast_llm
        self.planner = PlannerAgent(
            uow_factory=uow_factory,
            session_id=session_id,
            agent_config=agent_config,
            llm=effective_planner_llm,
            json_parser=json_parser,
            tools=planner_tools,
            token_counter=token_counter,
            context_window=context_window,
            metrics_collector=metrics_collector,
        )
        if skills_prompt:
            self.planner._system_prompt += "\n\n" + skills_prompt
        logger.debug(f"Planning Agent created successfully, session id: {self._session_id}")

        self.react = ReActAgent(
            uow_factory=uow_factory,
            session_id=session_id,
            agent_config=agent_config,
            llm=llm,
            json_parser=json_parser,
            tools=tools,
            token_counter=token_counter,
            context_window=context_window,
            tool_cache=tool_cache,  # 工具结果缓存: 透传(PlannerAgent不调用工具,无需传)
            tool_execution_config=tool_execution_config,  # 工具并行执行: 透传配置(仅ReActAgent需要)
            idempotent_registry=idempotent_registry,  # 幂等工具调用去重注册表: 透传(仅ReActAgent需要)
            metrics_collector=metrics_collector,  # 可观测性指标收集器: 透传
            budget_tracker=budget_tracker,  # Batch 39 / 方向2+3: 预算追踪器透传(75%告警+超限观测+策略切换)
            tool_result_archiver=tool_result_archiver,  # 超长结果外置归档器: 透传(仅ReActAgent执行工具)
            context_store=context_store,  # E4溢出句柄登记处: 透传(归档引用注入句柄+摘要)
            tool_approval_gate=tool_approval_gate,  # Q3工具审批门禁: 透传(仅ReActAgent执行工具)
        )
        if skills_prompt:
            self.react._system_prompt += "\n\n" + skills_prompt
        # U2 Bot 固定人设: 版本不可变,首轮写入memory后持续一致
        if bot_persona:
            self.planner._system_prompt += "\n\n" + bot_persona
            self.react._system_prompt += "\n\n" + bot_persona
        # Batch 40 / 方向3: 从 ReActAgent 获取 shell 画像器引用(供 snapshot 合并)
        self._shell_profiler = self.react._shell_profiler
        logger.debug(f"Execution Agent created successfully, session id: {self._session_id}")

    def _status_text(self, key: str, **params) -> str:
        """按当前计划的工作语言取用户可见过程文案

        Args:
            key: 文案键（见 ``app.domain.agents.language._STATUS_TEXTS``）
            **params: 文案占位符取值

        Returns:
            目标语言文案；计划未记录语言时回退中文（关闭态与现状一致）
        """
        return status_text(key, self.plan.language or None, **params)

    async def cancel_background_tasks(self) -> None:
        """取消所有后台异步任务(会话停止时调用)

        委托给 ShellTool 和 MCPTool 的 cancel_background_tasks 取消
        shell_execute(async_mode=true) 与 MCP 工具(mcp_* async_mode=true)
        启动的后台任务。异常不抛出(仅记录警告),确保不影响主流程的会话停止。
        """
        # 1. 取消 ShellTool 后台任务
        if self._shell_tool:
            try:
                self._shell_tool.cancel_background_tasks()
            except Exception as e:
                logger.warning(
                    f"Session [{self._session_id}] failed to cancel ShellTool background async tasks (non-blocking): {e}"
                )
        # 2. 取消 MCPTool 后台任务
        if self._mcp_tool:
            try:
                self._mcp_tool.cancel_background_tasks()
            except Exception as e:
                logger.warning(
                    f"Session [{self._session_id}] failed to cancel MCPTool background async tasks (non-blocking): {e}"
                )

    @property
    def shell_default_session_id(self) -> Optional[str]:
        """ShellTool消息级默认会话id(方案B委托,供runner流式轮询兜底)"""
        return self._shell_tool.default_session_id

    def bind_shell_progress_publisher(
            self, publisher: Callable[[str], Awaitable[None]]
    ) -> None:
        """绑定长任务进度发布器(方案C委托,由AgentTaskRunner在任务启动时调用)

        发布器写入任务输出流(is_streaming=True),三类长等待路径周期性发布心跳,
        重置SSE消费侧无事件超时计时器,防止长命令被300s硬超时误杀:
        - ShellTool: 同步收割轮询期间(轮询等待命令完成)
        - TaskCallbackTool: task_wait阻塞等待期间(P11异步回调/MCP异步任务)
        - ReActAgent.summarize: SUMMARIZING阶段慢速/挂死LLM调用期间
          (会话9843490e实锤: 非流式汇总调用无事件产出,看门狗误杀后用户
          收到"任务执行超时(300秒无响应)"而非兜底交付)

        Args:
            publisher: 发布器
        """
        self._progress_publisher = publisher
        self._shell_tool.set_progress_notifier(publisher)
        self._task_callback_tool.set_progress_notifier(publisher)
        # S1: Worker委派等待期同享心跳通道(防主会话300s无事件看门狗误杀)
        if self._worker_delegate_tool is not None:
            self._worker_delegate_tool.set_progress_notifier(publisher)

    def _trace_startup(self, phase: str) -> None:
        """首响应分段埋点: 以chat入口T0为基准上报Flow阶段耗时(纯日志, 无行为变化)"""
        t0 = getattr(self, "_startup_t0", None)
        if not isinstance(t0, (int, float)):
            return
        try:
            logger.info(
                f"startup_trace session={self._session_id} phase={phase} "
                f"elapsed_ms={int((time.monotonic() - t0) * 1000)}"
            )
        except Exception as e:
            logger.debug(f"Failed to report first-response timing (ignored): {e}")

    async def invoke(self, message: Message) -> AsyncGenerator[BaseEvent, None]:
        """传递消息，运行流，调用planner&react智能体组合完成任务并返回对应事件

        Args:
            message: 消息内容
        """
        await self._reset_round_state(message)
        selected_skill_names = await self._prepare_phase_context()

        session = await self._load_session_or_raise()
        await self._prepare_resumed_session(session, message)
        await self._activate_session(session)
        logger.info(f"Planner&ReAct flow received message: {message.message[:50]}...")

        attachment_skill_names = await self._detect_and_inject_attachment_skills(message)
        # 技能使用回执: 本轮实际注入的技能名(显式选择+附件自动匹配),
        # 前端据此在用户提问气泡内打"使用技能"标记; 无技能时零事件零噪声
        used_skill_names = list(dict.fromkeys([*selected_skill_names, *attachment_skill_names]))
        if used_skill_names:
            yield SkillEvent(skills=used_skill_names)

        step = None

        # U7 Bot 预算: 会话累计基线来自 Redis(失败按0基线),本轮增量由usage sink累加
        if self._bot_budget is not None:
            await self._bot_budget.load_session_usage()

        # 首响应埋点: Flow启动段完成(任务分类/记忆/技能/知识库注入/状态翻RUNNING)
        self._trace_startup("flow_started")
        while True:
            # U7 Bot 预算: 每个流转阶段前判定一次,硬上限命中即真实中断
            if self._bot_budget is not None:
                budget_stop = self._check_bot_budget(step)
                if budget_stop is not None:
                    yield budget_stop
                    break
            if self.status == FlowStatus.IDLE:
                logger.info(f"Planner&ReAct flow state changed from {FlowStatus.IDLE} to {FlowStatus.PLANNING}")
                self.status = FlowStatus.PLANNING
                continue
            if self.status == FlowStatus.PLANNING:
                async for event in self._run_planning_phase(message):
                    yield event
                continue
            if self.status == FlowStatus.EXECUTING:
                self.plan.status = ExecutionStatus.RUNNING

                step = self.plan.get_next_step()

                if not step:
                    logger.info(f"Planner&ReAct flow state changed from {FlowStatus.EXECUTING} to {FlowStatus.SUMMARIZING}")
                    self.status = FlowStatus.SUMMARIZING
                    # U5: 阶段切换(压缩前)写入任务工作笔记,供下一轮规划读取
                    await self._persist_task_state()
                    # U4: 阶段切换点压缩+重建状态块(开关关闭时立即返回,零行为变化)
                    await self._compress_on_phase_switch()
                    continue

                async for event in self._run_executing_phase(step, message):
                    yield event
                continue
            if self.status == FlowStatus.UPDATING:
                async for event in self._run_updating_phase(step):
                    yield event
                continue
            if self.status == FlowStatus.SUMMARIZING:
                async for event in self._run_summarizing_phase(message):
                    yield event
                continue
            if self.status == FlowStatus.COMPLETED:
                self.plan.status = ExecutionStatus.COMPLETED
                self.status = FlowStatus.IDLE
                yield PlanEvent(status=PlanEventStatus.COMPLETED, plan=self.plan)
                break
        yield DoneEvent()
        logger.info("Planner&ReAct flow finished processing task messages")

    def _check_bot_budget(self, step) -> Optional[ErrorEvent]:
        """U7 Bot 预算判定：软阈值告警；硬上限 observe 记录 / enforce 中断

        返回非 None 表示需要向用户产出中断说明并结束本轮。
        """
        from app.core.metrics import observe_bot_budget_event

        tracker = self._bot_budget
        verdict = tracker.soft_breach()
        if verdict is not None:
            logger.warning(
                "Session [%s]%s", self._session_id, tracker.build_soft_notice(verdict),
            )
            observe_bot_budget_event(tracker.bot_key, tracker.mode, "soft_exceeded")

        hard = tracker.hard_breach()
        if hard is None:
            return None
        if not tracker.enforcing:
            # observe: 只告警/metrics，不打断用户任务（文案不宣称“已停止”）
            logger.warning(
                "Session [%s] Bot budget hit single hard limit (observe, no interrupt): used %s / limit %s",
                self._session_id, hard.used, hard.limit,
            )
            observe_bot_budget_event(tracker.bot_key, tracker.mode, "hard_observed")
            return None
        step_no, step_desc = self._bot_budget_position(step)
        notice = tracker.build_notice(hard, step_no, step_desc)
        logger.warning("Session [%s] Bot budget hard-limit interrupt: %s", self._session_id, notice)
        observe_bot_budget_event(tracker.bot_key, tracker.mode, "hard_blocked")
        if self.plan is not None:
            self.plan.status = ExecutionStatus.FAILED
            for pending in self.plan.steps:
                if not pending.done:
                    pending.status = ExecutionStatus.FAILED
                    pending.error = "Bot预算达到单次上限"
        return apply_guidance(ErrorEvent(
            error=notice,
            error_code="BOT_BUDGET_EXCEEDED",
            retryable=False,
            user_message=notice,
        ))

    def _bot_budget_position(self, step) -> tuple:
        """中断位置：第几步 + 步骤描述（无法定位时返回 0/规划阶段）"""
        if step is None:
            return 0, ""
        step_no = 0
        if self.plan is not None:
            try:
                step_no = self.plan.steps.index(step) + 1
            except ValueError:
                step_no = 0
        return step_no, (getattr(step, "description", "") or "")[:60]

    @property
    def done(self) -> bool:
        """只读属性，返回流是否运行结束"""
        return self.status == FlowStatus.IDLE
