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

以状态机方式编排规划、执行、计划更新与总结阶段，并处理预算、等待与完成核对。
"""
import asyncio
import logging
import os
import re
import time
from typing import AsyncGenerator, Awaitable, Optional, Callable, List, TYPE_CHECKING

from app.core.features import (
    CompletionGateMode,
    get_completion_gate_mode,
    is_reply_language_enabled,
    is_task_notes_enabled,
)
from app.domain.ports.integration.browser import Browser
from app.domain.ports.llm.json_parser import JSONParser
from app.domain.ports.llm.llm import LLM
from app.domain.ports.sandbox.sandbox import Sandbox
from app.domain.ports.sandbox.contract import (
    DELIVERABLE_SCAN_EXTENSIONS,
    DELIVERABLE_SCAN_GLOB_PATTERNS,
    INTERMEDIATE_PATH_PREFIXES,
    SANDBOX_WORKDIR,
    is_user_upload_path,
)
from app.domain.ports.search.search import ContentFetcher, SearchEngine
from app.domain.ports.task.callback import TaskCallbackManager
from app.domain.app_config.models.app_config import AgentConfig, DeepResearchConfig, FilePresentationConfig, ToolExecutionConfig
from app.domain.sessions.models.event import BaseEvent, PlanEvent, PlanEventStatus, TitleEvent, MessageEvent
from app.domain.sessions.models.event import DoneEvent, ErrorEvent, SandboxScanEvent, SkillEvent, SkillSuggestionEvent
from app.domain.sessions.models.event import ToolEvent, ToolEventStatus
from app.domain.sessions.models.event import CompletionCheckEvent
from app.domain.files.models.file import File
from app.domain.memory.models.memory import Memory
from app.domain.memory.models.memory_config import DEFAULT_MEMORY_CONFIG as _CFG
from app.domain.sessions.models.message import Message
from app.domain.sessions.models.plan import Plan, Step, ExecutionStatus
from app.domain.sessions.models.session import SessionStatus
from app.domain.skills.models.skill import Skill
from app.domain.agents.delivery.deliverable_validator import evaluate_final_message
from app.domain.agents.orchestration.planner_agent import PlannerAgent
from app.domain.agents.orchestration.react_agent import ReActAgent
from app.domain.agents.classification.task_type_classifier import classify_with_llm
from app.domain.agents.classification.skill_extract_judge import should_suggest_skill_extraction
from app.domain.memory.models.memory_config import load_context_state_block_config
from app.domain.agents.delivery.completion_gate import evaluate as evaluate_completion_gate
from app.domain.sessions.context.state_block import build_state_block, is_state_block
from app.domain.sessions.context.task_notes import (
    build_task_state,
    enforce_byte_cap,
    render_task_notes,
)
from app.domain.agents.delivery.deliverable_verifier import (
    VERDICT_FAILED,
    VERDICT_PASSED,
    VERDICT_UNVERIFIABLE,
    DeliverableVerifier,
    VerificationReport,
)
from app.domain.experiments.experiment_resolver import ExperimentResolver
from app.domain.agents.delivery.failure_guidance import apply_guidance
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
from app.domain.agents.core.llm_tier_router import resolve_fast_llm
from app.domain.skills.services.skill_service import SkillService
from app.domain.skills.cache.prompt_cache import SkillsPromptCache
from app.domain.files.services.presentation import DeliveryValidationResult, FilePresentationService
from app.domain.agents.core.token_counter import TokenCounter
from app.domain.agents.orchestration.base_flow import BaseFlow, FlowStatus
from app.domain.agents.orchestration.plan_update_policy import should_skip_update_plan, MAX_CONSECUTIVE_SKIPS
from app.domain.agents.language import (
    pick_localized,
    resolve_session_working_language,
    resolve_working_language,
    status_text,
)
from app.domain.ports.storage.uow import IUnitOfWork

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

_MAX_INJECT_LENGTH = 1500
_MAX_OSS_KEY_DISPLAY = 120

# 历史摘要段落标记(带结束标记,支持续接会话每轮重建刷新)
_HISTORY_SUMMARY_MARKER = "[历史操作摘要]"
_HISTORY_SUMMARY_END_MARKER = "[/历史操作摘要]"

# 话题切换判定prompt(P3任务边界): 轻量LLM 1-token输出,复用classify_with_llm的降级模式
# 判定为new时重置双Agent任务上下文,防止新任务被上一轮轨迹锚定(会话aad21c64根因)
_TOPIC_SHIFT_PROMPT_ZH = """判断用户新消息与上一任务的关系,仅输出一个词(不要其他内容):
- new: 新消息是一个与上一任务无关的全新任务
- followup: 新消息是上一任务的追问/补充/修改/延续

上一任务: {previous}
用户新消息: {message}

判断(仅输出new或followup):"""

_TOPIC_SHIFT_PROMPT_EN = """Decide the relationship between the user's new message and the previous task. Output exactly one word (nothing else):
- new: the new message is an entirely new task unrelated to the previous task
- followup: the new message is a follow-up/supplement/modification/continuation of the previous task

Previous task: {previous}
User's new message: {message}

Decision (output only new or followup):"""
_TOPIC_SHIFT_TIMEOUT = 5.0  # 判定超时(秒),超时降级为followup(保留历史,不误删追问上下文)

# 会话内对话历史补种上限: 直答通道不写入Agent记忆,续接的完整Agent轮次
# 需从当前会话事件流补齐最近对话,避免模型误判"上下文没有历史对话"
_MAX_HYDRATE_DIALOG_MESSAGES = 20

# 批次45 沙箱交付物主动扫描配置
# 设计原则: 沙箱文件系统是交付物的唯一真相源,不依赖LLM声明(attachments)或文本(result)
# 批次S3.2: 路径与扩展名契约收敛至 sandbox_contract(单一定义点,与 agent_task_runner 共享)
_SANDBOX_SCAN_MAX_FILES = 30  # 扫描结果上限(防爆炸)
# 轮次文件基线(Redis键前缀): 每条新用户消息(新一轮)开始时记录沙箱侧时间戳,
# 汇总阶段只交付该时间点之后产生/更新的文件。沙箱与会话文件跨轮持久, 不按轮
# 过滤会导致"本轮未生成文件却仍显示上一轮交付物"(续接WAITING不刷新, 同轮
# 文件仍可交付)。时间取自沙箱自身(date +%s), 无跨机时钟偏差; Redis不可用时
# 降级为进程内基线, 再不可用则回退全量扫描。
_ROUND_SCOPE_KEY_PREFIX = "round_scope:"
_ROUND_SCOPE_TTL_SECONDS = 24 * 3600  # 覆盖会话超时, 过期即视为无基线

# 批次45 附件门禁配置(done前0附件回退EXECUTING追加生成步骤)
# 仅对强制交付物任务类型生效,避免误伤问答/研究类任务(交付物为文本答案)
_DELIVERABLE_REQUIRED_TASK_TYPES = frozenset({"data_analysis"})  # 强制交付物门禁的任务类型
_DELIVERABLE_RETRY_MAX = 1  # 门禁重试上限(防死循环: LLM再次未生成则放行summarize)

# Q2交付验证环: 判据核验修复上限(防死循环: 超限降级交付并在时间线明示未达项)
_VERIFICATION_RETRY_MAX = 2
# 未达项在修复步骤/降级提示中的展示上限(防长清单刷屏)
_VERIFICATION_FAILURE_DISPLAY_LIMIT = 5

# 阈值统一由 MemoryConfig 管理
# 交付物过滤规则单一数据源为 FilePresentationConfig;
# 此处模块级常量仅为兼容既有测试引用,取值与 FilePresentationConfig 默认值保持一致。
_FILE_PRESENTATION_CONFIG = FilePresentationConfig()
_MAX_DELIVERABLE_FILES = _FILE_PRESENTATION_CONFIG.max_deliverable_files
_NON_RETRYABLE_ERROR_MARKER = _CFG.non_retryable_error_marker

# 模块级默认FilePresentationService实例,供 _get_relevant_files 在测试跳过__init__时兜底
_DEFAULT_FILE_PRESENTATION = FilePresentationService()


class PlannerReActFlow(BaseFlow):
    """规划与执行流"""

    # 首响应分段埋点基准(chat入口T0, 由AgentService在任务创建后绑定;
    # 类级默认值保证绕过__init__构造的测试实例访问不抛AttributeError)
    _startup_t0: Optional[float] = None
    _startup_plan_logged: bool = False
    # 本轮工作语言（invoke 入口按当前消息+会话历史解析；关闭态为 None）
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
        # DeepResearchTool保持停用(维持2026-09-15下线决策,注入同一
        # SearchTool实例的注释块保留以便后续恢复):
        # deep_research_tool = DeepResearchTool(
        #     search_tool=search_tool,
        #     llm=llm,
        #     json_parser=json_parser,
        #     max_depth=deep_research_config.max_depth if deep_research_config else 2,
        #     results_per_search=deep_research_config.results_per_search if deep_research_config else 5,
        #     max_insights=deep_research_config.max_insights if deep_research_config else 20,
        #     time_limit=deep_research_config.time_limit_seconds if deep_research_config else 120,
        #     budget_tracker=budget_tracker,
        # )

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

    async def _verify_plan_criteria(self, known_files: List[str]) -> VerificationReport:
        """Q2交付验证环: 汇总计划验收判据并核验,返回核验报告(空报告=关闭/无判据/核验器异常)

        三态结论(passed/failed/unverifiable)分别计入AGENT_DELIVERY_GUARD;
        unverifiable不参与修复回退(存量计划向后兼容),但绝不按通过计,
        由调用方在交付时间线明示。核验器异常本身也降级为"无报告"放行。
        """
        if not getattr(self._agent_config, "delivery_verification_enabled", True):
            return VerificationReport()
        criteria = [
            criterion.strip()
            for step in (self.plan.steps if self.plan else [])
            for criterion in (step.acceptance_criteria or [])
            if criterion and criterion.strip()
        ]
        if not criteria:
            return VerificationReport()
        try:
            from app.core.metrics import AGENT_DELIVERY_GUARD

            verifier = DeliverableVerifier(sandbox=self._sandbox, session_id=self._session_id)
            report = await verifier.verify(criteria, known_files)
            for verdict in (VERDICT_PASSED, VERDICT_FAILED, VERDICT_UNVERIFIABLE):
                count = report.count(verdict)
                if count:
                    AGENT_DELIVERY_GUARD.labels(stage="criteria_check", result=verdict).inc(count)
            AGENT_DELIVERY_GUARD.labels(stage="criteria_verify", result=report.verdict).inc()
            return report
        except Exception as e:
            logger.warning(f"Session [{self._session_id}] delivery verification loop raised an error (fallback pass-through): {e}")
            return VerificationReport()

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
        """传递消息，运行流，在六中调用planner&react智能体组合完成任务并返回对应事件

        Args:
            message: 消息内容
        """
        # Q3审批意图识别: 注入用户本条消息原话(记忆中role=user混有运行时任务指令,
        # 直接扫描会把用户批准误判为拒绝;每轮invoke重置,跨副本由审计表承担)
        self.planner.set_user_utterance(message.message)
        self.react.set_user_utterance(message.message)
        # 本轮工作语言：供系统提示注入块/过程文案选择中英版本（关闭态为 None）
        self._working_language = await resolve_session_working_language(
            self._uow_factory, self._session_id, message.message,
        )
        # 工具调用预算重置(project_memory: 新用户消息时重置会话级工具调用计数)
        # 放在 Flow 入口而非 BaseAgent.invoke,保持核心循环精简(符合 project_memory 硬约束)
        self._budget_tracker.reset()
        # Batch 39 / 方向2: 按任务类型动态调整预算(研究类+deep_research,数据分析类+search_web)
        # Batch 40 / 方向2: 集成 ExperimentResolver, A/B 实验分组驱动预算调整
        # Batch 40 / 方向4: LLM 增强 — 关键词未命中时调用 LLM 1-token 分类(3层降级)
        # 改用planner轻量LLM(thinking=disabled),任务分类无需high reasoning,节省~20s/会话
        # E1快慢分级: fast档优先(小模型快响应),未配置时维持planner轻量档,语义不变
        task_type = await classify_with_llm(
            message.message,
            llm=resolve_fast_llm(self._fast_llm, self._planner_llm),  # E1: fast→planner档位指标同源
        )
        self._experiment_group, adjustments = self._experiment_resolver.resolve(self._session_id)
        self._budget_tracker.adjust_for_task_type(task_type, adjustments=adjustments)
        if task_type != "general":
            logger.info(
                f"Session [{self._session_id}] task type [{task_type}], experiment group [{self._experiment_group}], "
                f"tool budgets dynamically adjusted"
            )
        # Batch 30: 重置连续跳过计数器(新用户消息触发新计划周期)
        self._consecutive_skipped_updates = 0
        self._force_plan_update = False
        # 批次45 保存任务类型供附件门禁判断 + 重置门禁重试计数(新用户消息触发新周期)
        self._current_task_type = task_type
        self._deliverable_retry_count = 0
        # Q2交付验证环: 新用户消息重置判据修复计数(新计划周期)
        self._verification_retry_count = 0
        # U4: 新用户消息重置阶段切换压缩标记(每轮最多重建一次状态块)
        self._phase_switch_compressed = False
        # U5: 新用户消息 = 新一轮(笔记按轮次记录,阶段写入门控重置)
        self._task_notes_round += 1
        self._task_notes_written_phase = ""
        # Q1进展监督: 新用户消息重置工具调用轨迹与介入升级计数(新周期)
        self._recent_tool_calls = []
        if self._watchdog is not None:
            self._watchdog.reset_escalation()

        # 延迟注入MCP工具摘要: MCPTool在AgentTaskRunner.invoke()中initialize后才填充工具列表,
        # 此处确保在首次Planner调用前注入摘要(首注入后仅在工具集增长时更新)
        # MCP工具直接加载: ReAct阶段通过按步骤关键词自动装配MCP工具schema
        # 按需补装(P2): 后台慢服务就绪后工具集增长, 摘要变化时重新注入最新清单
        mcp_summary = self._mcp_tool.get_tools_summary()
        if mcp_summary and mcp_summary != self._mcp_summary_text:
            self._mcp_summary_text = mcp_summary
            self.planner._system_prompt += pick_localized(
                f"\n\n[MCP工具列表]\n{mcp_summary}\n"
                f"请在步骤描述中引用需要的MCP工具名,"
                f"ReAct执行阶段会按步骤关键词自动装配对应MCP工具schema。",
                f"\n\n[MCP工具列表]\n{mcp_summary}\n"
                f"Reference the needed MCP tool names in each step description; the ReAct "
                f"execution stage loads the matching MCP tool schema automatically by step keywords.",
                self._language(),
            )

        # 延迟注入A2A能力摘要: A2ATool在AgentTaskRunner.invoke()中initialize后才有agent cards,
        # 此处确保在首次Planner调用前注入A2A能力摘要(仅成功注入一次),让Planner能规划委托远程Agent
        # 修复: 仅当get_capability_hint()返回非None时才置_a2a_hint_injected=True,
        # 避免A2A服务未加载完成时标志位被提前置True导致后续agent cards加载后不再注入
        if not self._a2a_hint_injected:
            a2a_hint = self._a2a_tool.get_capability_hint()
            if a2a_hint:
                self._a2a_hint_injected = True  # 仅成功注入时置True
                self.planner._system_prompt += pick_localized(
                    f"\n\n[A2A远程Agent列表]\n{a2a_hint}\n"
                    f"当任务可委托给远程Agent完成时,在步骤描述中明确"
                    f"'使用call_remote_agent委托XXX Agent完成XXX',"
                    f"ReAct执行阶段通过get_remote_agent_cards查看详情→call_remote_agent调用。"
                    f"多个相互独立的子任务可合并为一次delegate_remote_agents并行委派。",
                    f"\n\n[A2A远程Agent列表]\n{a2a_hint}\n"
                    f"When a task can be delegated to a remote agent, state in the step description: "
                    f"'use call_remote_agent to delegate XXX to agent YYY'. In the ReAct stage, call "
                    f"get_remote_agent_cards for details, then call_remote_agent. Multiple independent "
                    f"subtasks can be dispatched in parallel with one delegate_remote_agents call.",
                    self._language(),
                )

        # 延迟注入知识库能力摘要: 异步惰性查询(首次置位后复用缓存,无库时零注入)
        if not self._knowledge_hint_injected and self._knowledge_tool is not None:
            knowledge_hint = await self._knowledge_tool.get_capability_hint()
            if knowledge_hint:
                self._knowledge_hint_injected = True
                self.planner._system_prompt += pick_localized(
                    f"\n\n[知识库列表]\n{knowledge_hint}\n"
                    f"当任务涉及用户私有文档/资料时,在步骤描述中明确"
                    f"'使用search_knowledge_base检索XXX',"
                    f"ReAct执行阶段按检索结果回答并标注来源(知识库/文档名)。",
                    f"\n\n[知识库列表]\n{knowledge_hint}\n"
                    f"When a task involves the user's private documents or materials, state in the "
                    f"step description: 'use search_knowledge_base to retrieve XXX'. In the ReAct "
                    f"stage, answer from the retrieved results and cite the source (knowledge base / "
                    f"document name).",
                    self._language(),
                )

        # U5任务工作笔记: 每轮首步注入 goal/next/constraints(≤1200字),供Planner规划
        await self._inject_task_notes()

        # 冻结快照注入用户长期记忆(L2/M1): 会话内仅注入一次,中途新沉淀不改动
        # 提示词(保prefix cache); Planner与ReAct同步注入消除双Agent认知割裂
        # (仅注入Planner时ReAct对用户偏好"自我失忆", 生产实证)
        if not self._memory_snapshot_injected and self._user_memory_tool is not None:
            memory_snapshot = await self._user_memory_tool.get_memory_snapshot()
            if memory_snapshot:
                self._memory_snapshot_injected = True
                _memory_block = pick_localized(
                    f"\n\n[用户长期记忆]\n{memory_snapshot}\n"
                    f"以上为该用户跨会话沉淀的偏好与事实, 规划与执行时默认遵循;"
                    f"用户本次指令与记忆冲突时以本次指令为准;"
                    f"更多细节可用memory_search检索, 新的稳定偏好可用memory_save沉淀。",
                    f"\n\n[用户长期记忆]\n{memory_snapshot}\n"
                    f"The above are this user's preferences and facts accumulated across sessions; "
                    f"follow them by default when planning and executing. If they conflict with the "
                    f"current instruction, the current instruction wins. Use memory_search for more "
                    f"details and memory_save to persist new stable preferences.",
                    self._language(),
                )
                self.planner._system_prompt += _memory_block
                self.react._system_prompt += _memory_block

        # 注入个人技能索引: 渐进披露(仅name+description), 指南全文
        # 经get_skill_guide按需加载(个人技能同名优先); 无技能时零注入;
        # Planner与ReAct同步注入(执行侧同样需感知可复用技能)
        if not self._skill_index_injected and self._skill_authoring_tool is not None:
            skill_index = await self._skill_authoring_tool.get_skill_index()
            if skill_index:
                self._skill_index_injected = True
                _skill_block = pick_localized(
                    f"\n\n[技能]\n{skill_index}\n"
                    f"以上为该用户沉淀的专属技能, 任务匹配时优先复用"
                    f"(用get_skill_guide加载指南后按步骤执行);"
                    f"完成可复用的新方法时可用skill_save沉淀。",
                    f"\n\n[技能]\n{skill_index}\n"
                    f"The above are skills this user has saved; reuse them first when a task "
                    f"matches (load the guide with get_skill_guide and follow its steps). When you "
                    f"complete a reusable new method, save it with skill_save.",
                    self._language(),
                )
                self.planner._system_prompt += _skill_block
                self.react._system_prompt += _skill_block

        # 注入本轮显式选择的技能(/ 调用): 仅本轮上下文, 不安装/不执行脚本
        selected_skill_names = await self._inject_selected_skills()

        # 本地执行面动态提示: 会话内仅注入一次(S4按目标环境分叉)
        self._inject_local_env_hint()

        async with self._uow_factory() as uow:
            session = await uow.session.get_by_id(self._session_id)
        if not session:
            raise ValueError(f"会话[{self._session_id}]不存在, 请核实后尝试")

        if session.status != SessionStatus.PENDING:
            logger.debug(f"Session [{self._session_id}] is not idle; rolling back data to ensure the message list format is correct")
            await self.planner.roll_back(message)
            await self.react.roll_back(message)

            # P3任务边界判定: 仅上一轮任务已结束时判定话题切换。
            # 判据不能用session.status —— agent_service._create_task 会为保障输出展示
            # 把已完成会话的COMPLETED强制改回RUNNING(生产会话70e72b46实证),
            # 此时status恒为RUNNING导致判定永不触发。改用"最近计划已结束/末事件为done"判据。
            topic_shift = False
            if self._previous_round_finished(session):
                topic_shift = await self._detect_topic_shift(message, session)
            if topic_shift:
                await self._reset_agents_task_context()

            logger.info(f"Session [{self._session_id}] resumed, performing pre-compression")
            await self.planner.compact_memory()
            await self.react.compact_memory()

            await self._strip_historical_images()
            if not topic_shift:
                # 追问/延续: 先补齐缺失的会话内对话历史,再重建历史摘要段落与
                # 交付物清单注入上下文;话题切换时上下文已重置,均跳过避免旧任务锚定
                await self._hydrate_memory_from_session_events(session, message)
                await self._inject_key_facts(message)
                await self._inject_deliverables_context(session)

        if session.status == SessionStatus.RUNNING:
            logger.debug(f"Session [{self._session_id}] is running and a new message was passed")
            self.status = FlowStatus.PLANNING

        if session.status == SessionStatus.WAITING:
            logger.debug(f"Session [{self._session_id}] is waiting and a new message was passed")
            self.status = FlowStatus.EXECUTING

        async with self._uow_factory() as uow:
            await uow.session.update_status(self._session_id, SessionStatus.RUNNING)

        self.plan = session.get_latest_plan()
        # 清理上一轮遗留的末步晋升答案,防止本轮未执行步骤时汇总误用旧答案
        self.react.take_promoted_final_answer()
        # 轮次文件基线: 新一轮(空闲/并发新消息)记录沙箱时间戳,汇总阶段仅交付该时间点
        # 之后的文件; WAITING续接属同一轮,不刷新,保证挂起前已生成的文件仍可交付
        if session.status != SessionStatus.WAITING:
            await self._mark_round_start()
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
            elif self.status == FlowStatus.PLANNING:
                logger.info("Planner&ReAct flow started creating plan")

                async for event in self.planner.create_plan(message):
                    if isinstance(event, PlanEvent) and event.status == PlanEventStatus.CREATED:
                        self.plan = event.plan
                        logger.info(f"Planner&ReAct flow created plan successfully, total: {len(event.plan.steps)} steps")
                        # 首响应埋点: Planner首个计划产出(段末, 之后即首个step running)
                        if not getattr(self, "_startup_plan_logged", False):
                            self._startup_plan_logged = True
                            self._trace_startup("plan_ready")

                        yield TitleEvent(title=event.plan.title)
                        yield MessageEvent(role="assistant", message=event.plan.message)

                    yield event

                logger.info(f"Planner&ReAct flow state changed from {FlowStatus.PLANNING} to {FlowStatus.EXECUTING}")
                self.status = FlowStatus.EXECUTING

                if not self.plan or len(self.plan.steps) == 0:
                    logger.info("Planner&ReAct flow failed to create plan or has no sub-steps")
                    self.status = FlowStatus.COMPLETED
            elif self.status == FlowStatus.EXECUTING:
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

                logger.info(f"Planner&ReAct flow started executing step {step.id}: {step.description[:50]}...")
                # 可观测性: 步骤执行计数(含重试)
                if self._metrics_collector:
                    self._metrics_collector.increment("step_count")
                    if step.retry_count > 0:
                        self._metrics_collector.increment("step_retry_count")
                # Q1进展监督: 每步执行前评估(规则层常开+fast档语义复核;
                # observe只告警,enforce命中注入一次性修正提示随本步query生效——
                # message浅拷贝注入,原始消息与memory语义不受污染;评估异常静默放行)
                effective_message = message
                if self._watchdog is not None:
                    try:
                        assessment = await self._watchdog.assess(
                            done_step_digests=[
                                (s.status.value, s.description or "", (s.result or "")[:120])
                                for s in self.plan.steps if s.done
                            ],
                            recent_tool_calls=self._recent_tool_calls,
                            language=self.plan.language or None,
                        )
                        action = self._watchdog.decide_action(assessment)
                        if action in ("degrade_delivery", "terminate"):
                            # 三级降级交付/四级终止: 用户可见说明 + 未执行步骤标记失败 + 转总结
                            for pending in self.plan.steps:
                                if not pending.done:
                                    pending.status = ExecutionStatus.FAILED
                                    pending.error = self._status_text("watchdog_aborted_step")
                            # 关闭交付门禁/验证环的自动补生成,避免把"终止/降级"又拉回执行
                            self._deliverable_retry_count = _DELIVERABLE_RETRY_MAX
                            self._verification_retry_count = _VERIFICATION_RETRY_MAX
                            if action == "terminate":
                                self.plan.status = ExecutionStatus.FAILED
                                yield apply_guidance(ErrorEvent(
                                    error=self._status_text(
                                        "watchdog_terminated", reason=assessment.reason,
                                    ),
                                    error_code="WATCHDOG_TERMINATED",
                                    retryable=True,
                                    user_message=self._watchdog.build_user_notice(
                                        assessment, self.plan.language or None,
                                    ),
                                ))
                            else:
                                yield MessageEvent(
                                    role="assistant",
                                    message=self._watchdog.build_user_notice(
                                        assessment, self.plan.language or None,
                                    ),
                                )
                            logger.warning(
                                f"Session [{self._session_id}] Watchdog intervention [{action}]: {assessment.reason}"
                            )
                            self.status = FlowStatus.SUMMARIZING
                            # U5: 降级进入总结前先落一份工作笔记
                            await self._persist_task_state()
                            # U4: Watchdog降级进入总结前同样压缩+重建(每轮仅一次)
                            await self._compress_on_phase_switch()
                            continue
                        if action in ("reprompt", "force_replan"):
                            hint = self._watchdog.build_correction_hint(
                                assessment, self.plan.language or None,
                            )
                            effective_message = message.model_copy(
                                update={"message": f"{message.message}\n\n{hint}"}
                            )
                            if action == "force_replan":
                                # 二级介入: 本步结束后强制走计划更新,不留"省调用"跳过
                                self._force_plan_update = True
                            logger.info(
                                f"Session [{self._session_id}] Watchdog intervention [{action}]: {assessment.reason}"
                            )
                    except Exception as wd_err:
                        logger.debug(f"Watchdog assessment raised an error (silently passing): {wd_err}")
                async for event in self.react.execute_step(self.plan, step, effective_message):
                    # Q1规则层R2输入: 收集最近工具调用轨迹(同名同参判定用)
                    if isinstance(event, ToolEvent) and event.status == ToolEventStatus.CALLED:
                        self._recent_tool_calls.append(
                            (event.function_name, str(event.function_args))
                        )
                        if len(self._recent_tool_calls) > 20:
                            self._recent_tool_calls = self._recent_tool_calls[-20:]
                    yield event

                logger.info(f"Compressing {self.react.name} Agent memory/context")
                # 优化: 步骤后条件化压缩 — 低token压力时跳过compact_memory
                # 原逻辑: 每步骤无条件compact_memory+save_memory,低压力时数据库IO浪费~50-100ms/次
                # 新逻辑: compact_memory_if_needed内部基于predict_token_pressure判断,
                #         safe级别跳过,moderate/high/critical才执行压缩
                await self.react.compact_memory_if_needed()

                # 步骤完成后调用Planner更新计划
                # 例外1: 迭代溢出失败时跳过update_plan,直接进入总结(LLM已无法自主脱困,调用无意义)
                # 例外2(Batch 30): 顺序独立步骤成功且产出未被后续引用时,跳过update_plan节省LLM调用
                if step.status == ExecutionStatus.FAILED and step.error \
                        and _NON_RETRYABLE_ERROR_MARKER in step.error:
                    logger.warning(f"Step [{step.id}] failed due to iteration overflow, skipping plan update and going directly to summary")
                    self.status = FlowStatus.SUMMARIZING
                    # U5: 迭代溢出降级前先落一份工作笔记
                    await self._persist_task_state()
                    # U4: 迭代溢出降级进入总结前同样压缩+重建(每轮仅一次)
                    await self._compress_on_phase_switch()
                elif self._force_plan_update:
                    # 二级介入强制重排: 跳过"省调用"优化,必须走一次update_plan
                    self._force_plan_update = False
                    self._consecutive_skipped_updates = 0
                    logger.info(f"Step [{step.id}] Watchdog forced replan, bypassing skip strategy to update the plan directly")
                    self.status = FlowStatus.UPDATING
                elif should_skip_update_plan(step, self.plan, self._consecutive_skipped_updates):
                    # Batch 30: 条件化跳过 — 成功且产出未被引用且未达安全网上限
                    self._consecutive_skipped_updates += 1
                    logger.info(
                        f"Step [{step.id}] completed with output not referenced later, skipping update_plan "
                        f"(consecutive skips {self._consecutive_skipped_updates}/{MAX_CONSECUTIVE_SKIPS})"
                    )
                    self.status = FlowStatus.EXECUTING  # 直接执行下一步
                else:
                    # 必须更新: COMPLETED(产出被引用/安全网) 或 FAILED(非溢出,需恢复决策)
                    self._consecutive_skipped_updates = 0  # 重置连续跳过计数
                    self.status = FlowStatus.UPDATING
            elif self.status == FlowStatus.UPDATING:
                logger.info("Planner&ReAct flow started updating plan")
                async for event in self.planner.update_plan(self.plan, step):
                    yield event

                logger.info(f"Planner&ReAct flow state changed from {FlowStatus.UPDATING} to {FlowStatus.EXECUTING}")
                self.status = FlowStatus.EXECUTING
            elif self.status == FlowStatus.SUMMARIZING:
                logger.info("PlannerReAct flow started summarizing")

                # 交付物智能选择 — 从全量文件中筛选与最终答案相关的文件
                all_files = await self._get_session_file_paths()

                # 批次46: 始终扫描沙箱并合并(治本: shell_execute生成的文件不在session.files中)
                # 根因: LLM通过shell_execute运行脚本生成PPT/MD等交付物,这些文件不经过write_file,
                # 因此不被session.files追踪。原逻辑仅在session.files为空时扫描,会漏掉这些文件
                # (session.files有过程文件如.py脚本时不会触发扫描,导致真实交付物未被发现)。
                # 修复: 始终扫描沙箱,将扫描发现的新文件与session.files合并(去重保序),
                # 并通过SandboxScanEvent回传给Runner同步到OSS+DB
                # 修复: md/txt 已作为合法交付物纳入扫描范围, 本轮新生成的文本
                # 交付物可直接进入summarize, 不再依赖用户显式指定格式
                scanned, round_scoped = await self._scan_sandbox_deliverables()
                stale_files: list[str] = []
                if round_scoped:
                    # 轮次基线生效: session.files与沙箱均跨轮持久,不得把上一轮交付物
                    # 计入本轮(本轮未生成文件时,对话下方不应再显示旧轮文件)
                    stale_files = [fp for fp in all_files if fp not in set(scanned)]
                    if stale_files:
                        logger.info(
                            f"Session [{self._session_id}] round baseline active, excluded {len(stale_files)} "
                            f"non-current-round deliverables: {stale_files[:5]}"
                        )
                    existing_set = set(all_files)
                    new_files = [fp for fp in scanned if fp not in existing_set]
                    if new_files:
                        logger.info(
                            f"Session [{self._session_id}] batch 46 sandbox scan active, "
                            f"found {len(new_files)} unsynced deliverables: {new_files}"
                        )
                        # 通过事件回传给Runner并发同步到OSS+DB
                        yield SandboxScanEvent(file_paths=new_files)
                    all_files = list(scanned)
                elif scanned:
                    existing_set = set(all_files)
                    new_files = [fp for fp in scanned if fp not in existing_set]
                    if new_files:
                        logger.info(
                            f"Session [{self._session_id}] batch 46 sandbox scan active, "
                            f"found {len(new_files)} unsynced deliverables: {new_files}"
                        )
                        # 通过事件回传给Runner并发同步到OSS+DB
                        yield SandboxScanEvent(file_paths=new_files)
                    # 合并: session.files + 沙箱扫描结果(去重保序,沙箱扫描结果优先)
                    all_files = list(dict.fromkeys(scanned + all_files))

                # 批次45 附件门禁 — data_analysis任务0文件时回退EXECUTING追加生成步骤
                # 触发条件: 扫描后仍0文件 + 强制交付物任务类型 + 未超重试上限
                # 重试上限防死循环: LLM再次未生成则放行summarize(降级文本交付)
                if (not all_files
                        and self._current_task_type in _DELIVERABLE_REQUIRED_TASK_TYPES
                        and self._deliverable_retry_count < _DELIVERABLE_RETRY_MAX):
                    self._deliverable_retry_count += 1
                    logger.warning(
                        f"Session [{self._session_id}] attachment gate triggered: "
                        f"task type [{self._current_task_type}] has 0 deliverables, "
                        f"reverting to EXECUTING to append a generation step (attempt {self._deliverable_retry_count})"
                    )
                    yield MessageEvent(
                        role="assistant",
                        message=self._status_text("deliverable_retry"),
                    )
                    # 追加确定性生成步骤(省一次update_plan LLM调用,描述已明确)
                    self.plan.steps.append(
                        Step(description=self._status_text("deliverable_step"))
                    )
                    self.status = FlowStatus.EXECUTING
                    continue

                # Q2 交付验证环 — 计划验收判据核验(泛化批次45门禁: 从"0文件"到"判据级")
                # 未达且未超修复上限 → 回退EXECUTING追加修复步骤;超限 → 降级交付并在
                # 时间线明示未达项(红线保持: 全自动核验,严禁向用户提问)。
                # "无法判定"默认不触发修复(存量计划向后兼容),但必须在交付摘要可见;
                # 严格开关(delivery_verification_strict_unverifiable)可将其并入阻塞项。
                criteria_report = await self._verify_plan_criteria(all_files)
                blocking = criteria_report.blocking_details(
                    getattr(self._agent_config, "delivery_verification_strict_unverifiable", False),
                )
                unverifiable_note = ""
                if criteria_report.unverifiable_count:
                    shown_unknown = "; ".join(
                        criteria_report.unverifiable_details[:_VERIFICATION_FAILURE_DISPLAY_LIMIT]
                    )
                    unverifiable_note = self._status_text(
                        "unverifiable_note",
                        count=criteria_report.unverifiable_count,
                        criteria=shown_unknown,
                    )
                if blocking:
                    shown = "; ".join(blocking[:_VERIFICATION_FAILURE_DISPLAY_LIMIT])
                    if self._verification_retry_count < _VERIFICATION_RETRY_MAX:
                        self._verification_retry_count += 1
                        logger.warning(
                            f"Session [{self._session_id}] delivery verification loop triggered: "
                            f"{len(blocking)} criteria unmet, "
                            f"reverting to EXECUTING to append a fix step (attempt {self._verification_retry_count})"
                        )
                        yield MessageEvent(
                            role="assistant",
                            message=self._status_text("verification_retry"),
                        )
                        self.plan.steps.append(Step(
                            description=self._status_text(
                                "verification_retry_step", criteria=shown,
                            )
                        ))
                        self.status = FlowStatus.EXECUTING
                        continue
                    # 修复超限: 降级交付,未达项在时间线明示(不阻塞summarize)
                    logger.warning(
                        f"Session [{self._session_id}] delivery verification loop fix limit exceeded ({_VERIFICATION_RETRY_MAX}), "
                        f"degraded delivery; unmet: {shown}; unverifiable: {criteria_report.unverifiable_count}"
                    )
                    yield MessageEvent(
                        role="assistant",
                        message=(
                            self._status_text("verification_degraded", criteria=shown)
                            + (f";{unverifiable_note}" if unverifiable_note else "")
                        ),
                    )
                elif unverifiable_note:
                    # 无硬失败但有无法判定项: 不阻断交付,但结果必须对用户可见
                    logger.warning(
                        f"Session [{self._session_id}] delivery verification loop has unverifiable criteria "
                        f"({criteria_report.unverifiable_count}), delivering as-is"
                    )
                    yield MessageEvent(
                        role="assistant",
                        message=self._status_text(
                            "verification_unverifiable", note=unverifiable_note,
                        ),
                    )

                # SUMMARIZING 核心交付逻辑(终极异常兜底: 文件筛选/校验/summarize任一环节抛异常时,
                # 仍须交付已有文件,严禁0附件结束会话。根因: 历史会话因Step未导入/校验抛错/
                # summarize流式异常等导致整个SUMMARIZING块崩溃,异常传播到AgentTaskRunner._emit_degraded_summary,
                # 该方法attachments=[],导致用户"没有最终交付、没有返回交付内容及文件")
                try:
                    # 本轮最终回答全文(用于结束后判定是否值得提炼为技能)
                    final_answer_text = ""
                    relevant_files = await self._get_relevant_files(all_files)
                    if relevant_files:
                        logger.info(f"Smart deliverable selection: {len(all_files)} files → {len(relevant_files)} relevant")
                    else:
                        relevant_files = all_files

                    # 交付前校验清单 — 对LLM可见的交付物列表进行完整性/空文件/重复/过程文件/临时文件校验
                    # 校验通过的有效附件作为summarize的known_files,确保用户拿到的是真实可用的交付物
                    # 异常时不阻塞summarize(降级为原始声明,保证交付)
                    # 日志策略: 有过滤时输出完整INFO报告(运维需关注),通过时输出简化INFO(仅声明/有效数,避免噪音)
                    validation_result = await self._validate_deliverables(relevant_files)
                    if validation_result.total_filtered > 0:
                        logger.info(f"Session [{self._session_id}] deliverable validation report (filtered): {validation_result.log_report()}")
                        # 用校验后的有效附件替换relevant_files,确保summarize仅向用户呈现真实可用的交付物
                        relevant_files = validation_result.valid_attachments if validation_result.valid_attachments else relevant_files
                    else:
                        logger.info(
                            f"Session [{self._session_id}] deliverable validation passed: "
                            f"declared={validation_result.total_declared}, valid={validation_result.total_valid}"
                        )

                    # summarize失败兜底 — 捕获ErrorEvent，构造基于步骤结果的兜底交付
                    # 根因: 流式_invoke_llm_stream空输出 + 降级_invoke_llm空内容/抛RuntimeError时，
                    # summarize会yield ErrorEvent，导致用户完全得不到交付。此处拦截ErrorEvent，
                    # 用最后完成步骤的result构造兜底MessageEvent(is_final=True)，保障交付质量不降级。
                    summarize_failed = False
                    # 批次46: 跟踪summarize是否产出了带附件的最终事件
                    # 根因: summarize可能因LLM返回空attachments或流式事件未写DB,
                    # 导致最终交付消息attachments为空。此处跟踪并在必要时兜底。
                    delivered_with_attachments = False
                    async for event in self.react.summarize(
                        known_files=relevant_files,
                        progress_notifier=self._progress_publisher,
                        language=self.plan.language,
                    ):
                        if isinstance(event, ErrorEvent):
                            logger.warning(f"summarize returned ErrorEvent, enabling fallback delivery: {event.error}")
                            summarize_failed = True
                            continue
                        # 仅最终答案事件（非流式）需要附件兜底，流式delta不携带附件
                        if isinstance(event, MessageEvent) and not getattr(event, "is_streaming", False):
                            if event.is_final and not getattr(event, "is_thinking", False) and event.message:
                                final_answer_text = event.message
                            if not event.attachments and relevant_files:
                                # HTML安全网: HTML文件仅在LLM显式声明时交付,不自动填充
                                auto_fill = self._filter_html_from_auto_fill(relevant_files)
                                logger.warning(f"Summary result attachments empty, auto-filled {len(auto_fill)} relevant files")
                                event.attachments = [File(filepath=fp) for fp in auto_fill]
                            # 标记已产出带附件的最终事件(非空attachments视为有效交付)
                            if event.attachments:
                                delivered_with_attachments = True
                        yield event

                    # 兜底交付: summarize失败时，基于已完成的步骤结果构造最终回复，保障用户始终获得交付
                    if summarize_failed:
                        fallback_message = self._build_fallback_summary()
                        fallback_attachments = [File(filepath=fp) for fp in self._filter_html_from_auto_fill(relevant_files)]
                        logger.warning(
                            f"summarize failure fallback active, constructing fallback delivery: "
                            f"message length={len(fallback_message)}, attachments={len(fallback_attachments)}"
                        )
                        final_answer_text = fallback_message
                        yield MessageEvent(
                            role="assistant",
                            message=fallback_message,
                            attachments=fallback_attachments,
                            is_streaming=False,
                            is_final=True,
                        )
                    elif relevant_files and not delivered_with_attachments:
                        # 批次46: summarize成功但未产出带附件的最终事件时,补发交付
                        # 根因: summarize可能仅产出流式事件(is_streaming=True,不写DB),
                        # 或最终事件attachments为空(LLM未返回attachments且known_files为空)。
                        # 此处确保用户始终获得附件交付。
                        fallback_message = self._build_fallback_summary()
                        fallback_attachments = [File(filepath=fp) for fp in self._filter_html_from_auto_fill(relevant_files)]
                        logger.warning(
                            f"Session [{self._session_id}] summarize produced no event with attachments, re-delivering: "
                            f"attachments={len(fallback_attachments)}"
                        )
                        final_answer_text = fallback_message
                        yield MessageEvent(
                            role="assistant",
                            message=fallback_message,
                            attachments=fallback_attachments,
                            is_streaming=False,
                            is_final=True,
                        )
                except Exception as summarize_err:
                    # 终极兜底: 文件筛选/校验/summarize任一环节抛异常时,仍交付已有文件
                    # 防止异常传播到AgentTaskRunner._emit_degraded_summary(该方法attachments=[]导致0附件)
                    logger.exception(
                        f"Session [{self._session_id}] SUMMARIZING phase raised an error, enabling ultimate fallback delivery: {summarize_err}"
                    )
                    fallback_message = self._build_fallback_summary()
                    fallback_attachments = [File(filepath=fp) for fp in self._filter_html_from_auto_fill(all_files)]
                    logger.warning(
                        f"SUMMARIZING ultimate fallback active: "
                        f"message length={len(fallback_message)}, attachments={len(fallback_attachments)}"
                    )
                    final_answer_text = fallback_message
                    yield MessageEvent(
                        role="assistant",
                        message=fallback_message,
                        attachments=fallback_attachments,
                        is_streaming=False,
                        is_final=True,
                    )

                # U3 完成核对(warn): 只提示不阻断——本轮任务仍按原逻辑完成,
                # 仅把"尚未收口"的项汇总成可选事件交给前端折叠展示。
                # 判据未达直接复用上面的 blocking 结果(不重新解析/不改完成度文本启发);
                # 异步句柄/待回答/待审批在 flow 侧不可得, 由 evaluator 保留入参,
                # 供 runner 侧后续接线(本轮不涉及 runner 内部结构)。
                if get_completion_gate_mode() is CompletionGateMode.WARN:
                    gate_blockers = evaluate_completion_gate(
                        plan_steps=self.plan.steps if self.plan else [],
                        unmet_criteria=locals().get("blocking") or [],
                    )
                    if gate_blockers:
                        yield CompletionCheckEvent(
                            blockers=gate_blockers,
                            mode=CompletionGateMode.WARN.value,
                        )

                # 技能提炼建议: 本轮属复杂任务(经Planner执行), 由轻量LLM判断回答
                # 是否值得沉淀为技能; 问候/常识问答走直答链路不经过此处, 不会提示。
                # 仅 auto 模式做自动判定(manual/off 由用户手动触发或不展示入口)
                if (
                        final_answer_text
                        and self._skill_extraction_mode == "auto"
                        and await should_suggest_skill_extraction(
                            message.message, final_answer_text, self._planner_llm,
                        )
                ):
                    yield SkillSuggestionEvent()

                logger.info(f"PlannerReAct flow state changed from {FlowStatus.SUMMARIZING} to {FlowStatus.COMPLETED}")
                self.status = FlowStatus.COMPLETED
            elif self.status == FlowStatus.COMPLETED:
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

    async def _persist_task_state(self) -> bool:
        """U5: 阶段切换/压缩前写入任务工作笔记（默认关闭=不读不写）

        写入 sessions.memories[agent].task_state（JSONB 合并更新，无迁移）。
        同一阶段只写一次，避免每步重复落库。
        """
        if not is_task_notes_enabled() or self.plan is None:
            return False
        phase = getattr(self.status, "name", "")
        if self._task_notes_written_phase == phase:
            return False
        memory = getattr(self.react, "_memory", None)
        if memory is None:
            return False
        # 轮次取持久化笔记的历史值+1（flow 实例每轮重建，进程内计数不可靠）
        previous = getattr(memory, "task_state", None)
        previous_round = int(previous.get("round") or 0) if isinstance(previous, dict) else 0
        round_no = max(previous_round + 1, self._task_notes_round)
        state = enforce_byte_cap(build_task_state(
            self.plan, phase=phase, round_no=round_no,
        ))
        memory.task_state = state
        memory._dirty = True
        self._task_notes_written_phase = phase
        try:
            async with self._uow_factory() as uow:
                await uow.session.save_memory(self._session_id, self.react.name, memory)
            memory.mark_clean()
        except Exception as e:
            logger.warning(f"Session [{self._session_id}] failed to persist task notes (still effective in this replica): {e}")
        logger.info(
            "task_notes_write session=%s phase=%s round=%s done=%d next=%d truncated=%s",
            self._session_id, phase, round_no,
            len(state.get("done") or []), len(state.get("next") or []),
            state.get("truncated", False),
        )
        return True

    async def _read_task_state(self) -> dict:
        """U5: 从会话记忆读取任务笔记（读不到按无笔记继续）"""
        if not is_task_notes_enabled():
            return {}
        try:
            async with self._uow_factory() as uow:
                memory = await uow.session.get_memory(self._session_id, self.react.name)
        except Exception as e:
            logger.warning(f"Session [{self._session_id}] failed to read task notes (continuing without notes): {e}")
            return {}
        state = getattr(memory, "task_state", None)
        return state if isinstance(state, dict) and state else {}

    async def _inject_task_notes(self) -> str:
        """U5: 每轮首步把笔记注入 Planner 提示（替换上一轮块，不逐轮堆叠）"""
        if not is_task_notes_enabled():
            return ""
        state = await self._read_task_state()
        block = render_task_notes(state)
        if not block:
            return ""
        prompt = getattr(self.planner, "_system_prompt", "") or ""
        if self._task_notes_block:
            prompt = prompt.replace(self._task_notes_block, "")
        self.planner._system_prompt = f"{prompt.rstrip()}\n\n{block}"
        self._task_notes_block = block
        logger.info(
            "task_notes_read session=%s round=%s goal=%s next=%s",
            self._session_id, state.get("round"), state.get("goal"),
            state.get("next") or [],
        )
        return block

    async def _compress_on_phase_switch(self) -> bool:
        """U4: 阶段切换时压缩上下文并重建状态块（默认关闭）

        - 开关关闭：直接返回 False（零压缩、零注入，与现状逐行为一致）；
        - 开关开启：先压缩一次 ReAct 记忆，再把 ≤8000 字符的状态块插到
          系统提示之后（phase/goal/pending/last event + 溢出句柄摘要）；
        - 压缩或重建失败只告警：保留原上下文继续总结，不阻断交付；
        - 每轮最多执行一次（_phase_switch_compressed 在 invoke 入口重置）。
        """
        if getattr(self, "_phase_switch_compressed", False):
            return False
        cfg = load_context_state_block_config()
        if not cfg.enabled:
            return False
        self._phase_switch_compressed = True
        try:
            await self.react.compact_memory()
        except Exception as e:
            logger.warning(f"Session [{self._session_id}] phase-switch compression failed (keeping original context): {e}")
            return False

        try:
            memory = getattr(self.react, "_memory", None)
            if memory is None:
                return False
            block = build_state_block(
                phase=getattr(self.status, "name", str(self.status)),
                goal=self._state_block_goal(),
                pending=self._state_block_pending(),
                last_event=self._state_block_last_event(),
                spill_records=self._state_block_spill_records(),
                max_chars=cfg.max_chars,
            )
            messages = [m for m in memory.messages if not is_state_block(m)]
            messages.insert(1 if messages else 0, {"role": "system", "content": block})
            memory.messages = messages
            memory.metrics.message_count = len(messages)
            memory._dirty = True
        except Exception as e:
            logger.warning(f"Session [{self._session_id}] state block rebuild failed (keeping original context): {e}")
            return False

        try:
            async with self._uow_factory() as uow:
                await uow.session.save_memory(self._session_id, self.react.name, memory)
            memory.mark_clean()
        except Exception as e:
            logger.warning(f"Session [{self._session_id}] failed to persist state block (still effective in this replica): {e}")
        logger.info(
            "Session [%s] phase-switch compression complete: phase=%s state block=%d chars spill handles=%d",
            self._session_id, getattr(self.status, "name", ""), len(block),
            len(self._state_block_spill_records()),
        )
        return True

    def _state_block_goal(self) -> str:
        """状态块目标：优先计划目标，缺失时回退标题"""
        if self.plan is None:
            return ""
        return getattr(self.plan, "goal", "") or getattr(self.plan, "title", "") or ""

    def _state_block_pending(self) -> List[str]:
        """状态块未完成项：未完成步骤的序号与描述"""
        if self.plan is None:
            return []
        return [
            f"第{index}步 {step.description}"
            for index, step in enumerate(self.plan.steps, 1) if not step.done
        ]

    def _state_block_last_event(self) -> str:
        """状态块最近事件：最后一个已完成步骤及其结果摘要"""
        if self.plan is None:
            return ""
        for index, step in reversed(list(enumerate(self.plan.steps, 1))):
            if step.done:
                result = (step.result or "").strip()
                return f"第{index}步完成：{step.description} → {result[:160]}"
        return ""

    def _state_block_spill_records(self) -> List:
        """状态块溢出句柄：ContextStore 本地登记（无登记处时为空）"""
        store = getattr(self.react, "_context_store", None)
        if store is None:
            return []
        try:
            return store.list_records()
        except Exception as e:
            logger.debug(f"Session [{self._session_id}] overflow handle read raised an error (skipped): {e}")
            return []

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

    async def _strip_historical_images(self) -> None:
        """清理Agent历史记忆中的图片base64数据

        批次 28 修复: BaseAgent 只有 _uow_factory,不存在 _uow 属性。
        原代码 `async with agent._uow` 在 PlannerAgent 上触发 AttributeError,
        导致续接会话(用户发送"继续")时整个流程崩溃。
        修复为通过 _uow_factory() 创建临时 uow,与 BaseAgent 既有模式(L117)对齐。
        """
        for agent in [self.planner, self.react]:
            await agent._ensure_memory()
            if agent._memory and agent._memory.messages:
                agent._memory.messages = Memory.strip_image_data(agent._memory.messages)
                async with agent._uow_factory() as uow:
                    await uow.session.save_memory(agent._session_id, agent.name, agent._memory)
                agent._memory.mark_clean()

    def _inject_local_env_hint(self) -> None:
        """本地执行面动态提示注入(E2收口/AF轮: 文案与判据单点收敛于execution_env)

        会话内仅一次; 四分支(prefer_local在线强化/默认在线引导/prefer_local
        离线降级/桌面来源离线说明BJ)由领域路由器构建, 节点离线且web来源时
        零注入(回归红线)。
        """
        from app.domain.agents.runtime.execution_env import (
            ExecutionEnvSnapshot,
            build_env_hint_blocks,
        )

        if self._local_env_hint_injected:
            return
        snapshot = ExecutionEnvSnapshot.from_local_tool(
            self._local_shell_tool, self._prefer_local,
            client_origin=self._client_origin,
        )
        _env_block = build_env_hint_blocks(snapshot, self._language())
        if _env_block:
            self._local_env_hint_injected = True
            self.planner._system_prompt += _env_block
            self.react._system_prompt += _env_block
        # 零注入(离线+web来源): 不标记, 节点后续上线可再注入(与迁移前行为一致)

    async def _hydrate_memory_from_session_events(self, session, message: Message) -> None:
        """从当前会话事件流补齐Agent记忆中的最近对话历史

        直答通道(DirectReplyRunner)不维护Agent记忆: 简单问答轮次之后紧接的
        完整Agent轮次会看到"上下文没有历史对话",从而误用跨会话召回代替当前
        对话上下文。

        仅在记忆完全缺少对话消息时补种;已有记忆(工具轨迹/压缩摘要/话题切换
        后的重置结果)保持不动,避免重复或污染。

        Args:
            session: 当前会话(含已持久化事件流)
            message: 本轮用户消息(用于定位并排除当前消息事件)
        """
        dialog = self._recent_dialog_before_message(session, message.message)
        if not dialog:
            return
        for agent in (self.planner, self.react):
            await agent._ensure_memory()
            memory = getattr(agent, "_memory", None)
            if memory is None:
                continue
            if any(
                    Memory.get_message_role(item) in ("user", "assistant")
                    for item in memory.messages
            ):
                continue
            if not memory.messages:
                # 与BaseAgent._add_to_memory首入语义一致: 系统提示必须在首位
                memory.add_message({
                    "role": "system", "content": agent._system_prompt,
                })
            memory.add_messages(dialog)
            logger.info(
                f"Session [{self._session_id}] Agent[{agent.name}] conversation history "
                f"backfilled from session events ({len(dialog)} messages)"
            )
            if not memory.dirty:
                continue
            try:
                async with self._uow_factory() as uow:
                    await uow.session.save_memory(self._session_id, agent.name, memory)
                memory.mark_clean()
            except Exception as e:
                logger.warning(
                    f"Session [{self._session_id}] failed to persist backfilled history "
                    f"for Agent [{agent.name}]: {e}"
                )

    @staticmethod
    def _recent_dialog_before_message(session, current_text: str) -> List[dict]:
        """提取当前消息之前的最近对话消息

        当前消息按"最后一条文本相同的用户消息事件"定位并排除,避免本轮指令被
        重复注入;思考增量/心跳/非最终助手回复不纳入。

        Args:
            session: 当前会话(读取 events)
            current_text: 本轮用户消息文本

        Returns:
            按时间序排列的对话消息,最多 _MAX_HYDRATE_DIALOG_MESSAGES 条
        """
        events = getattr(session, "events", None) or []
        text = (current_text or "").strip()
        end = len(events)
        for index in range(len(events) - 1, -1, -1):
            event = events[index]
            if (
                    isinstance(event, MessageEvent)
                    and event.role == "user"
                    and (event.message or "").strip() == text
            ):
                end = index
                break
        dialog: List[dict] = []
        for event in events[:end]:
            if not isinstance(event, MessageEvent) or not event.message:
                continue
            if getattr(event, "is_heartbeat", False) or getattr(event, "is_thinking", False):
                continue
            if event.role == "assistant" and not (
                    getattr(event, "is_final", False) or getattr(event, "is_ask", False)
            ):
                continue
            if event.role not in ("user", "assistant"):
                continue
            dialog.append({"role": event.role, "content": event.message})
        # 尾部未获回复的用户消息(失败/重试轮)不构成有效历史,避免重复注入
        while dialog and dialog[-1]["role"] == "user":
            dialog.pop()
        return dialog[-_MAX_HYDRATE_DIALOG_MESSAGES:]

    async def _inject_key_facts(self, message: Message) -> None:
        """将关键事实注入Agent系统提示（Hermes Agent策展式记忆核心机制）

        每轮重建[历史操作摘要]段落(非幂等追加): 续接会话中关键事实随任务推进变化,
        marker幂等追加会把旧任务的"用户原始需求"永久锚定在系统提示中
        (会话aad21c64根因: 第二轮提问时系统提示仍携带第一轮需求,模型重答旧问题)。
        "用户原始需求"由调用方显式传入本轮消息,不再取记忆中的首条用户消息。
        """
        for agent in [self.planner, self.react]:
            await agent._ensure_memory()
            if agent._memory and agent._memory.messages:
                agent._memory.extract_key_facts()
                summary = agent._memory.get_summary_for_injection(current_request=message.message)
                if summary:
                    if len(summary) > _MAX_INJECT_LENGTH:
                        summary = summary[:_MAX_INJECT_LENGTH] + pick_localized(
                            "\n...(摘要已截断)", "\n...(summary truncated)", self._language(),
                        )
                    content = (
                        f"\n\n{_HISTORY_SUMMARY_MARKER}\n{summary}\n"
                        + pick_localized(
                            "说明: 以上是上一轮任务的历史记录(该任务已结束)。"
                            "仅当用户本轮消息是对上一轮的追问/续作时才参考;"
                            "若与本轮消息无关请直接忽略,不要复述或重新执行上一轮任务。\n",
                            "Note: the above is the history of the previous task (already finished). "
                            "Refer to it only when the current message follows up or continues that "
                            "task; otherwise ignore it and do not restate or re-execute the previous "
                            "task.\n",
                            self._language(),
                        )
                        + f"{_HISTORY_SUMMARY_END_MARKER}"
                    )
                    await self._refresh_system_prompt_section(
                        agent, _HISTORY_SUMMARY_MARKER, _HISTORY_SUMMARY_END_MARKER, content,
                    )

    @staticmethod
    def _previous_round_finished(session) -> bool:
        """判断上一轮任务是否已结束(供P3任务边界判定使用)

        不能用session.status: agent_service._create_task 为保障任务输出正常展示,
        会把已完成会话的COMPLETED强制改回RUNNING(生产会话70e72b46实证),
        导致flow.invoke看到的status恒为RUNNING。

        判据(按可靠性排序):
        1. 最近计划已结束(status=completed/failed) —— 正常任务轮的确定信号
        2. 末事件为done/error —— 兜底覆盖无计划的直接回复轮
        3. session.status=COMPLETED —— 兼容状态未被改写的历史快照

        Returns:
            True表示上一轮已结束,可判定话题切换;False表示任务进行中(用户插话必为追问)
        """
        plan = session.get_latest_plan() if hasattr(session, "get_latest_plan") else None
        if plan is not None:
            return bool(plan.done)
        events = getattr(session, "events", None) or []
        if events:
            last_type = ""
            last = events[-1]
            if isinstance(last, dict):
                last_type = last.get("type", "")
            elif hasattr(last, "type"):
                last_type = str(getattr(last, "type", ""))
            if last_type in ("done", "error"):
                return True
        return getattr(session, "status", None) == SessionStatus.COMPLETED

    async def _detect_topic_shift(self, message: Message, session) -> bool:
        """任务边界判定: 轻量LLM判断本轮消息是新任务还是上一轮任务的追问(P3)

        仅在上一轮任务已结束时由调用方触发。判定为话题切换时,
        调用方重置双Agent任务上下文,防止新任务被上一轮轨迹锚定。

        降级安全: LLM未配置/超时/解析失败/无历史参照一律返回False(视为追问,
        保留历史上下文,与既有行为一致,不会误删追问场景的历史)。
        """
        previous_task = ""
        plan = session.get_latest_plan()
        if plan:
            previous_task = f"{plan.title} {plan.goal}".strip()
        if not previous_task:
            # 无历史计划时从ReAct记忆取最近一条真实用户消息作为上一任务参照
            await self.react._ensure_memory()
            if self.react._memory:
                user_msgs = [
                    m for m in self.react._memory.messages
                    if Memory.get_message_role(m) == "user"
                       and not Memory._extract_text_from_content(m.get("content", ""))
                       .strip().startswith("你正在执行任务")
                ]
                if user_msgs:
                    previous_task = Memory._extract_text_from_content(
                        user_msgs[-1].get("content", "")
                    ).strip()[:200]
        if not previous_task:
            return False

        try:
            # 判定提示词按本轮消息语言选择；开关关闭或中文消息沿用中文母版
            language = (
                resolve_working_language(message.message)
                if is_reply_language_enabled() else None
            )
            template = pick_localized(_TOPIC_SHIFT_PROMPT_ZH, _TOPIC_SHIFT_PROMPT_EN, language)
            prompt = template.format(
                previous=previous_task[:200],
                message=message.message[:300],
            )
            response = await asyncio.wait_for(
                self._planner_llm.invoke(
                    messages=[{"role": "user", "content": prompt}],
                    tools=None,
                    response_format=None,
                ),
                timeout=_TOPIC_SHIFT_TIMEOUT,
            )
            raw = (response.get("content") or "").strip().lower()
            is_shift = "new" in raw and "followup" not in raw
            logger.info(
                f"Session [{self._session_id}] topic shift judgment: '{raw[:20]}' -> "
                f"{'new task' if is_shift else 'follow-up/continuation'}"
            )
            return is_shift
        except Exception as e:
            logger.debug(f"Session [{self._session_id}] topic shift judgment failed (fallback to follow-up): {e}")
            return False

    async def _reset_agents_task_context(self) -> None:
        """话题切换时重置双Agent任务上下文(P3)

        - 丢弃上一轮工具轨迹/会话进展摘要/关键事实,仅保留系统消息
          (新任务不需要上一轮任何对话内容;追问场景不触发重置,历史照常保留)
        - 移除系统提示中的[历史操作摘要]段落(重置后摘要已清空,旧段落会锚定旧任务)
        """
        for agent in (self.planner, self.react):
            await agent._ensure_memory()
            if not agent._memory:
                continue
            agent._memory.reset_task_context(keep_recent_dialogs=0)
            await self._refresh_system_prompt_section(
                agent, _HISTORY_SUMMARY_MARKER, _HISTORY_SUMMARY_END_MARKER, None,
            )
            if agent._memory.dirty:
                try:
                    async with agent._uow_factory() as uow:
                        await uow.session.save_memory(agent._session_id, agent.name, agent._memory)
                    agent._memory.mark_clean()
                except Exception as e:
                    logger.error(
                        f"Session [{self._session_id}] failed to persist memory after topic-shift reset of Agent [{agent.name}]: {e}"
                    )
        logger.info(f"Session [{self._session_id}] topic shift detected, reset both agents' task context")

    async def _inject_deliverables_context(self, session) -> None:
        """将历史交付物文件列表注入Agent系统提示，防止续接会话时丢失附件上下文"""
        delivered_files = []
        for f in session.files:
            if f.filepath:
                entry = f.filepath
                if f.key:
                    oss_key = f.key if len(f.key) <= _MAX_OSS_KEY_DISPLAY else f.key[:_MAX_OSS_KEY_DISPLAY - 3] + "..."
                    entry += f" (OSS: {oss_key})"
                delivered_files.append(entry)

        if not delivered_files:
            return

        if len(delivered_files) > _MAX_DELIVERABLE_FILES:
            delivered_files = delivered_files[:_MAX_DELIVERABLE_FILES]

        file_list_text = "\n".join(f"  - {fp}" for fp in delivered_files)
        context_block = pick_localized(
            f"\n\n[历史交付物文件]\n"
            f"以下文件已在之前的对话中生成并交付，请直接读取使用，不要重新生成:\n"
            f"{file_list_text}\n"
            f"注意：如果沙箱文件不存在（沙箱可能已重建），请使用OSS URL重新下载到沙箱后再读取。",
            f"\n\n[历史交付物文件]\n"
            f"The following files were generated and delivered earlier in this conversation; read "
            f"and reuse them directly, do not regenerate:\n"
            f"{file_list_text}\n"
            f"Note: if a sandbox file is missing (the sandbox may have been rebuilt), download it "
            f"again to the sandbox from its OSS URL before reading.",
            self._language(),
        )
        await self._append_to_system_prompt(self.planner, "[历史交付物文件]", context_block)
        await self._append_to_system_prompt(self.react, "[历史交付物文件]", context_block)

    def _build_fallback_summary(self) -> str:
        """summarize失败时的兜底交付 - 简化版

        策略: 直接列出已完成步骤的result，不做Markdown拼接
        (信任步骤result本身已是LLM生成的结构化文本)。

        命令样判废(会话9843490e实锤): 步骤结果JSON解析降级时step.result为
        LLM原文(react.py降级窗口2000字符),命令漂移输出会经兜底再次直达用户,
        命中looks_like_shell_command时改用通用文案,附件仍完整交付。
        """
        if not self.plan or not self.plan.steps:
            return "任务已执行完成，AI模型汇总遇到异常。请查看执行步骤与生成的文件。"

        completed = [s for s in self.plan.steps
                     if s.status == ExecutionStatus.COMPLETED and s.success and s.result]
        if not completed:
            return "任务已执行完成，AI模型汇总遇到异常。请查看执行步骤与生成的文件。"

        # 简单拼接: 最后一步result + 文件交付提示
        # 交付验收(与react.summarize同一入口): 清洗heredoc命令段后验收,
        # 判废(空文本/短命令/命令污染/超长内联脚本)改用通用文案,
        # 附件仍完整交付;观测信号仅上报指标不拦截。
        last = completed[-1]
        last_result, verdict = evaluate_final_message(last.result, stage="fallback")
        if not verdict.accepted:
            logger.warning(
                f"Fallback summary last-step result rejected (reason={verdict.reason}), using generic text: {last.result[:120]}"
            )
            parts = ["任务已执行完成，AI模型汇总遇到异常。请查看执行步骤与生成的文件。"]
        else:
            parts = [last_result.strip()]
        if len(completed) > 1:
            parts.append(f"\n\n(共完成{len(completed)}个步骤)")
        parts.append("\n\n请查看本次会话生成的文件附件获取完整交付内容。")
        return "\n".join(parts)

    def _round_scope_key(self) -> str:
        """轮次基线Redis键(会话级)"""
        return f"{_ROUND_SCOPE_KEY_PREFIX}{self._session_id}"

    async def _mark_round_start(self) -> None:
        """记录本轮起点时间戳(沙箱侧时间, 无跨机时钟偏差)

        写入Redis供续接/多副本读取; Redis不可用时仅保留进程内基线。
        失败静默, 不阻断主流程(最坏情形回退全量扫描)。
        """
        ts: Optional[float] = None
        try:
            result = await self._sandbox.exec_command(
                self._session_id, SANDBOX_WORKDIR, "date +%s", timeout=10,
            )
            if result and result.success and isinstance(result.data, dict):
                raw = (result.data.get("output") or "").strip()
                ts = float(raw) if raw else None
        except Exception as e:
            logger.debug(f"Session [{self._session_id}] failed to get sandbox time (fallback to local time): {e}")
        if ts is None:
            ts = time.time()
        self._round_scope_ts = ts
        try:
            from app.domain.ports.runtime.providers import get_redis

            await get_redis().client.set(
                self._round_scope_key(), str(ts), ex=_ROUND_SCOPE_TTL_SECONDS,
            )
        except Exception as e:
            logger.debug(f"Session [{self._session_id}] failed to write round baseline to Redis (using in-process baseline): {e}")

    async def _read_round_scope_ts(self) -> Optional[float]:
        """读取本轮起点时间戳(Redis优先, 进程内基线兜底)"""
        try:
            from app.domain.ports.runtime.providers import get_redis

            raw = await get_redis().client.get(self._round_scope_key())
            if raw:
                value = float(raw)
                self._round_scope_ts = value
                return value
        except Exception as e:
            logger.debug(f"Session [{self._session_id}] failed to read round baseline from Redis (using in-process baseline): {e}")
        return getattr(self, "_round_scope_ts", None)

    async def _find_round_deliverables(
        self, round_ts: float,
    ) -> Optional[list[str]]:
        """按本轮起点时间戳扫描新增/更新的交付物

        使用 find -newermt 以轮次起点为界, 旧轮遗留文件(含同路径文件本轮
        未重写)都不计入; 本轮重新生成覆盖同名文件的场景仍能正确纳入。

        Args:
            round_ts: 本轮起点时间戳(沙箱侧时间)

        Returns:
            路径列表; 扫描失败返回None(调用方降级为全量扫描)
        """
        name_clauses = " -o ".join(
            f"-name '*{ext}'" for ext in DELIVERABLE_SCAN_EXTENSIONS
        )
        command = (
            f"find {SANDBOX_WORKDIR} -maxdepth 1 -type f -newermt '@{round_ts}' "
            f"\\( {name_clauses} \\) 2>/dev/null"
        )
        try:
            result = await self._sandbox.exec_command(
                self._session_id, SANDBOX_WORKDIR, command, timeout=30,
            )
        except Exception as e:
            logger.debug(f"Session [{self._session_id}] round baseline scan failed (fallback to full scan): {e}")
            return None
        if not result or not result.success or not isinstance(result.data, dict):
            return None
        output = result.data.get("output")
        if not isinstance(output, str):
            return None
        seen: set = set()
        deliverables: list[str] = []
        for line in output.splitlines():
            path = line.strip()
            if not path or path in seen:
                continue
            if any(path.startswith(p) for p in INTERMEDIATE_PATH_PREFIXES):
                continue
            if is_user_upload_path(path):
                continue
            seen.add(path)
            deliverables.append(path)
            if len(deliverables) >= _SANDBOX_SCAN_MAX_FILES:
                break
        return deliverables

    async def _scan_sandbox_deliverables(self) -> tuple[list[str], bool]:
        """主动扫描沙箱交付物(批次45 )

        不依赖 LLM 声明(attachments)或 step.result 文本,直接以沙箱文件系统为真相源。
        优先按本轮基线标记扫描(只含本轮新增/更新文件), 标记不可用时降级全量扫描。
        扫描范围包含 .md/.txt(文本格式同样是合法交付物); workspace/tmp 路径由
        中间产物前缀过滤, 因此只识别根目录下的文本交付物。

        触发场景: SUMMARIZING 阶段 session.files 为空时(文件同步断裂兜底)。
        异常容错: 单个glob失败降级跳过;整体异常返回空(不阻塞summarize)。

        Returns:
            (去重后的交付物沙箱路径列表, 是否已按本轮基线过滤)
            第二个返回值用于调用方判断是否可用扫描结果替换全量会话文件列表,
            防止上一轮交付物串入本轮(本轮未生成文件时不应显示旧文件)
        """
        round_ts = await self._read_round_scope_ts()
        if round_ts is not None:
            round_paths = await self._find_round_deliverables(round_ts)
            if round_paths is not None:
                return round_paths, True

        seen: set = set()
        deliverables: list[str] = []
        try:
            for pattern in DELIVERABLE_SCAN_GLOB_PATTERNS:
                try:
                    result = await self._sandbox.find_files(SANDBOX_WORKDIR, pattern)
                except Exception as e:
                    logger.debug(f"Session [{self._session_id}] sandbox scan glob [{pattern}] failed, skipped: {e}")
                    continue
                if not result or not result.success or not result.data:
                    continue
                # find_files 返回 data 为文件路径列表
                paths = result.data if isinstance(result.data, list) else []
                for path in paths:
                    if not isinstance(path, str) or path in seen:
                        continue
                    # 过滤中间产物路径与用户上传原件(上传原件非AI交付物)
                    if any(path.startswith(p) for p in INTERMEDIATE_PATH_PREFIXES):
                        continue
                    if is_user_upload_path(path):
                        continue
                    seen.add(path)
                    deliverables.append(path)
                    if len(deliverables) >= _SANDBOX_SCAN_MAX_FILES:
                        return deliverables, False
        except Exception as e:
            logger.warning(f"Session [{self._session_id}] sandbox deliverable scan failed entirely (fallback to empty): {e}")
            return [], False
        return deliverables, False

    async def _get_session_file_paths(self) -> list[str]:
        """查询session.files获取所有已生成文件的沙箱路径列表

        过滤用户上传原件(会话21503702实锤): session.files含upload目录下的
        用户原件,混入known_files后会被summarize附件合并稀释最终交付列表。
        """
        try:
            async with self._uow_factory() as uow:
                session = await uow.session.get_by_id(self._session_id)
            if not session or not session.files:
                return []
            return [
                f.filepath for f in session.files
                if f.filepath and not is_user_upload_path(f.filepath)
            ]
        except Exception as e:
            logger.warning(f"Failed to query session file paths: {e}")
            return []

    async def _get_relevant_files(self, all_files: list[str]) -> list[str]:
        """筛选交付物文件(: 委托给FilePresentationService.select_deliverable_files)

        设计理念(参考5b54ddc): 信任LLM,代码层仅做类型过滤+截断,
        交付质量完全由提示词优化驱动,不引入评分或分组等复杂逻辑。

        策略:
        1. 类型过滤: 排除excluded_extensions中的临时文件(.tmp/.log等)
        2. 截断: 超过max_deliverable_files时取最近N个(按列表末尾)

        实际逻辑委托给FilePresentationService.select_deliverable_files,
        调用点保持不变;未注入file_presentation的测试实例使用模块级默认实例兜底。
        """
        file_presentation = getattr(self, '_file_presentation', None) or _DEFAULT_FILE_PRESENTATION
        return file_presentation.select_deliverable_files(all_files)

    @staticmethod
    def _filter_html_from_auto_fill(filepaths: list[str]) -> list[str]:
        """HTML自动填充安全网: HTML文件仅在LLM显式声明时交付,不自动填充

        防止浏览器操作/web_search等任务中生成的HTML中间产物(如保存的网页)被
        自动填充为交付物。HTML文件作为合法交付物时应由LLM在summarize中显式声明,
        而非由自动填充逻辑兜底交付。

        策略:
        - 优先返回非HTML文件列表(确保常规交付物优先自动填充)
        - 当文件列表全部为HTML时(用户明确要求HTML交付物场景),返回原列表
          避免因安全网导致0附件结束会话

        Args:
            filepaths: 待自动填充的文件路径列表

        Returns:
            过滤HTML后的文件路径列表(全为HTML时返回原列表)
        """
        non_html = [fp for fp in filepaths if not fp.lower().endswith((".html", ".htm"))]
        return non_html if non_html else filepaths

    async def _validate_deliverables(self, declared_attachments: list[str]) -> DeliveryValidationResult:
        """交付物交付前校验清单()

        委托给FilePresentationService.validate_deliverables,对LLM声明的attachments
        进行完整性/空文件/重复/过程文件/临时文件五项校验,产出量化指标(命中率/过滤率)。

        异常容错: 读取session.files失败时返回原始声明(不剔除),保证不阻塞summarize主流程。
        设计原则: 校验为增强项,不应阻塞交付链路;异常时降级为"全部声明有效"。

        Args:
            declared_attachments: 待校验的附件路径列表(通常来自_get_relevant_files筛选结果)

        Returns:
            DeliveryValidationResult: 校验结果(含有效附件列表+过滤统计+命中率)
        """
        # 读取session.files获取File对象列表(含size/sync_status,用于完整性/空文件校验)
        try:
            async with self._uow_factory() as uow:
                session = await uow.session.get_by_id(self._session_id)
            session_files = session.files if (session and session.files) else []
        except Exception as e:
            logger.warning(
                f"Session [{self._session_id}] failed to read session.files for delivery validation, skipping validation (fallback to all valid): {e}"
            )
            return DeliveryValidationResult(
                valid_attachments=list(declared_attachments),
                total_declared=len(declared_attachments),
                total_valid=len(declared_attachments),
            )
        return self._file_presentation.validate_deliverables(declared_attachments, session_files)

    @staticmethod
    async def _append_to_system_prompt(agent, marker: str, content: str) -> None:
        """向Agent已有memory的系统提示追加内容（幂等，marker已存在时跳过）

        用于续接会话场景：Agent的memory已从_system_prompt初始化，需通过此方法回填注入内容。
        首次会话时memory为空，此方法自动跳过（由_system_prompt通道覆盖）。

        批次 28 修复: 与 _strip_historical_images 同样的 AttributeError 问题,
        BaseAgent 不存在 _uow 属性,改用 _uow_factory() 创建临时 uow。
        """
        if not agent._memory or not agent._memory.messages:
            return
        system_msg = agent._memory.messages[0]
        existing = system_msg.get("content", "")
        if marker not in existing:
            system_msg["content"] = existing + content
        async with agent._uow_factory() as uow:
            await uow.session.save_memory(agent._session_id, agent.name, agent._memory)
        agent._memory.mark_clean()

    @staticmethod
    async def _refresh_system_prompt_section(
            agent, marker: str, end_marker: str, content: Optional[str]
    ) -> None:
        """重建Agent记忆系统提示中的指定段落(每轮刷新,区别于幂等追加的_append_to_system_prompt)

        - 移除带结束标记的新格式段落(marker...end_marker)
        - 兼容移除旧格式遗留段落(无结束标记: 从marker起,止于下一个顶级段落
          标记"\\n\\n["或文末——旧格式由历史版本的_append_to_system_prompt追加)
        - content为None/空时仅移除不追加(用于话题切换后清理历史摘要段落)
        - 段落无变更时跳过数据库写入

        用于[历史操作摘要]这类随每轮任务推进变化的段落: marker幂等追加会让
        旧任务信息永久锚定在系统提示中(会话aad21c64根因)。
        """
        if not agent._memory or not agent._memory.messages:
            return
        system_msg = agent._memory.messages[0]
        existing = system_msg.get("content", "")
        if not isinstance(existing, str):
            return  # 多模态list格式不含注入段落,无需刷新

        cleaned = existing
        # 1) 移除新格式段落(带结束标记,可安全全量替换)
        pattern = re.compile(
            r"\n\n" + re.escape(marker) + r".*?" + re.escape(end_marker),
            re.DOTALL,
        )
        cleaned = pattern.sub("", cleaned)
        # 2) 移除旧格式遗留段落(无结束标记): marker起,止于下一个"\n\n["顶级段落标记或文末
        #    旧段落内容为单行摘要+"\n  [分类]"事实行,不含"\n\n[",边界安全
        legacy_start = cleaned.find("\n\n" + marker)
        if legacy_start != -1:
            legacy_end = cleaned.find("\n\n[", legacy_start + 2)
            if legacy_end == -1:
                cleaned = cleaned[:legacy_start]
            else:
                cleaned = cleaned[:legacy_start] + cleaned[legacy_end:]

        if content:
            cleaned = cleaned + content
        if cleaned == existing:
            return  # 零变更,跳过持久化
        system_msg["content"] = cleaned
        async with agent._uow_factory() as uow:
            await uow.session.save_memory(agent._session_id, agent.name, agent._memory)
        agent._memory.mark_clean()

    async def _inject_selected_skills(self) -> list[str]:
        """注入本轮 / 选择的技能指南(仅本轮上下文)

        - 服务端已在任务创建时校验权限/状态, 此处只负责提示词装配
        - 不代表安装, 也不自动执行技能脚本

        Returns:
            实际注入指南的技能名列表(供 SkillEvent 回执前端打标)
        """
        if not self._selected_skills:
            return []
        names = [s.get("name", "") for s in self._selected_skills if s.get("name")]
        marker = f"[本轮指定技能: {', '.join(names)}]"
        if self._selected_skills_injected and marker in getattr(self.react, "_system_prompt", ""):
            return names

        guide_blocks = []
        injected_names: list[str] = []
        for skill in self._selected_skills:
            name = skill.get("name", "")
            guide = skill.get("guide", "") or ""
            if not name or not guide:
                continue
            truncated = SkillService.truncate_guide_for_injection(guide)
            guide_blocks.append(pick_localized(
                f"\n\n[技能指南: {name}]\n"
                f"用户本轮通过 / 选择了技能\"{name}\"。请优先按以下指南执行，"
                f"无需再次调用get_skill_guide；不要自行安装替代工具。\n\n{truncated}",
                f"\n\n[技能指南: {name}]\n"
                f"The user selected the skill \"{name}\" via / this turn. Follow the guide below "
                f"first; no need to call get_skill_guide again, and do not install substitute "
                f"tools on your own.\n\n{truncated}",
                self._language(),
            ))
            injected_names.append(name)
        if not guide_blocks:
            return []

        planner_hint = pick_localized(
            f"\n\n{marker}\n用户本轮显式选择了技能: {', '.join(names)}。"
            f"请在规划步骤中优先按对应技能指南安排执行。",
            f"\n\n{marker}\nThe user explicitly selected skills this turn: {', '.join(names)}. "
            f"Plan steps to follow the corresponding skill guides first.",
            self._language(),
        )
        react_hint = pick_localized(
            f"\n\n{marker}\n用户本轮显式选择了技能: {', '.join(names)}。",
            f"\n\n{marker}\nThe user explicitly selected skills this turn: {', '.join(names)}. ",
            self._language(),
        ) + "".join(guide_blocks)
        if marker not in self.planner._system_prompt:
            self.planner._system_prompt += planner_hint
        if marker not in self.react._system_prompt:
            self.react._system_prompt += react_hint
        await self._append_to_system_prompt(self.planner, marker, planner_hint)
        await self._append_to_system_prompt(self.react, marker, react_hint)
        self._selected_skills_injected = True
        return injected_names

    async def _detect_and_inject_attachment_skills(self, message: Message) -> list[str]:
        """根据用户附件自动检测相关技能，主动注入技能提示和操作指南

        双通道注入策略:
        1. _system_prompt通道: 首次会话时Agent从_system_prompt初始化memory，必须注入
        2. memory通道: 续接会话时memory已存在，需通过_append_to_system_prompt回填
        两个通道均做marker幂等检查，防止重复注入

        注入内容:
        - PlannerAgent: 技能名称+描述+附件路径（用于规划步骤时引用技能）
        - ReActAgent: 技能指南全文+附件路径+脚本路径+强制约束（用于执行时参考操作步骤）

        Returns:
            附件匹配到的技能名列表(供 SkillEvent 回执前端打标)
        """
        if not message.attachments:
            return []
        try:
            valid_paths = [fp for fp in message.attachments if fp and "." in fp]
            if not valid_paths:
                logger.warning(f"Attachment skill detection: all attachment paths invalid or missing extension: {message.attachments}")
                return []

            matched_skills = await self._skill_service.detect_skills_from_attachments(valid_paths)
            if not matched_skills:
                logger.info(f"Attachment skill detection: no matching skills, attachments: {valid_paths}")
                return []

            attachment_list = "\n".join(f"  - {fp}" for fp in message.attachments)
            for skill in matched_skills:
                skill_marker = f"[附件技能提示: {skill.name}]"
                guide_marker = f"[技能指南: {skill.name}]"

                # 向Planner注入技能提示（名称+描述，用于规划步骤引用）
                planner_hint = pick_localized(
                    f"\n\n{skill_marker}\n"
                    f"用户附件涉及技能\"{skill.name}\"({skill.description})。"
                    f"请在步骤描述中引用此技能，例如\"使用{skill.name}技能读取文件\"。\n"
                    f"用户附件文件:\n{attachment_list}",
                    f"\n\n{skill_marker}\n"
                    f"The user's attachments relate to the skill \"{skill.name}\" "
                    f"({skill.description}). Reference this skill in the step description, e.g. "
                    f"\"use the {skill.name} skill to read the file\".\n"
                    f"User attachments:\n{attachment_list}",
                    self._language(),
                )
                if skill_marker not in self.planner._system_prompt:
                    self.planner._system_prompt += planner_hint
                await self._append_to_system_prompt(self.planner, skill_marker, planner_hint)

                # 构建技能脚本路径提示
                scripts_hint = await self._build_scripts_path_hint(skill)

                # 向ReAct注入技能指南（全文+脚本路径+强制约束，用于执行时参考）
                guide = await self._skill_service.get_skill_guide(skill.name)
                if guide:
                    truncated_guide = SkillService.truncate_guide_for_injection(guide)
                    guide_block = pick_localized(
                        f"\n\n{guide_marker}\n"
                        f"⚠️ 此指南已注入上下文，必须按指南操作，无需再调用get_skill_guide。\n\n"
                        f"{truncated_guide}",
                        f"\n\n{guide_marker}\n"
                        f"⚠️ This guide is already injected into the context; follow it strictly "
                        f"and do not call get_skill_guide again.\n\n{truncated_guide}",
                        self._language(),
                    )
                    if guide_marker not in self.react._system_prompt:
                        self.react._system_prompt += guide_block
                    await self._append_to_system_prompt(self.react, guide_marker, guide_block)
                    react_hint = pick_localized(
                        f"\n\n{skill_marker}\n"
                        f"⚠️ 用户附件涉及技能\"{skill.name}\"，相关指南已注入上下文{guide_marker}。\n"
                        f"**必须优先按指南中的方法操作，禁止自行安装替代工具(如pip install/apt-get install)。**\n"
                        f"{scripts_hint}\n"
                        f"用户附件文件:\n{attachment_list}",
                        f"\n\n{skill_marker}\n"
                        f"⚠️ The user's attachments relate to the skill \"{skill.name}\"; its guide "
                        f"is injected into the context{guide_marker}.\n"
                        f"**You MUST follow the guide's method first; do not install substitute "
                        f"tools (e.g. pip install / apt-get install).**\n"
                        f"{scripts_hint}\n"
                        f"User attachments:\n{attachment_list}",
                        self._language(),
                    )
                else:
                    react_hint = pick_localized(
                        f"\n\n{skill_marker}\n"
                        f"用户附件涉及技能\"{skill.name}\"({skill.description})，请调用get_skill_guide获取操作指南后执行。\n"
                        f"{scripts_hint}\n"
                        f"用户附件文件:\n{attachment_list}",
                        f"\n\n{skill_marker}\n"
                        f"The user's attachments relate to the skill \"{skill.name}\" "
                        f"({skill.description}); call get_skill_guide for the operation guide, "
                        f"then execute.\n"
                        f"{scripts_hint}\n"
                        f"User attachments:\n{attachment_list}",
                        self._language(),
                    )
                if skill_marker not in self.react._system_prompt:
                    self.react._system_prompt += react_hint
                await self._append_to_system_prompt(self.react, skill_marker, react_hint)

            logger.info(f"Attachment skill detection: matched {len(matched_skills)} skills: {[s.name for s in matched_skills]}")
            return [s.name for s in matched_skills if s.name]
        except Exception as e:
            logger.warning(f"Attachment skill detection and injection failed (non-blocking): {e}")
            return []

    async def _build_scripts_path_hint(self, skill: Skill) -> str:
        """构建技能脚本在沙箱中的路径提示，引导Agent使用技能脚本而非自行安装工具"""
        scripts_dir = os.path.join(skill.path, "scripts")
        if not os.path.isdir(scripts_dir):
            return ""
        script_paths = []
        for root, dirs, files in os.walk(scripts_dir):
            for filename in files:
                local_path = os.path.join(root, filename)
                rel_path = os.path.relpath(local_path, skill.path).replace("\\", "/")
                sandbox_path = f"{SANDBOX_WORKDIR}/{rel_path}"
                script_paths.append(sandbox_path)
        if not script_paths:
            return ""
        path_list = "\n".join(f"  - {p}" for p in script_paths)
        return pick_localized(
            f"技能脚本(已在沙箱中可用，直接执行即可):\n{path_list}\n"
            f"示例: `python3 {script_paths[0]}`",
            f"Skill scripts (already available in the sandbox; run them directly):\n{path_list}\n"
            f"Example: `python3 {script_paths[0]}`",
            self._language(),
        )