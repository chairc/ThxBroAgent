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

"""Agent 公共基类。

保留构造、提示词、用户消息、工具按需装配与 invoke 主编排等门面职责；
LLM 调用、流式推送、工具执行与消息组装、记忆压缩、预算引导由同目录 Mixin 承载。
"""
import asyncio
import logging
from abc import ABC
from typing import Any, AsyncGenerator, Callable, Dict, List, Optional, TYPE_CHECKING

from app.domain.ports.llm.json_parser import JSONParser
from app.domain.ports.llm.llm import LLM
from app.domain.app_config.models.app_config import AgentConfig, ToolExecutionConfig
from app.domain.sessions.models.event import BaseEvent
from app.domain.memory.models.memory import Memory
from app.domain.ports.storage.uow import IUnitOfWork
from app.domain.observability import MetricsCollector
from app.domain.agents.tools.base import BaseTool
from app.domain.agents.tools.budget_tracker import ToolBudgetTracker
from app.domain.agents.tools.concurrency import ToolConcurrencyClassifier
from app.domain.agents.language import active_language
from app.domain.agents.core.token_counter import TokenCounter
from app.domain.agents.core.agent_llm import (
    AgentLlmMixin,
    _merge_streaming_tool_calls,  # noqa: F401 兼容既有再导出
)
from app.domain.agents.core.agent_streaming import AgentStreamingMixin
from app.domain.agents.core.agent_tool import AgentToolMixin
from app.domain.agents.core.agent_tool_messages import (
    AgentToolMessageMixin,
    _ParsedToolCall,  # noqa: F401 兼容既有再导出
)
from app.domain.agents.core.agent_invoke import AgentInvokeMixin, _ToolCallBatch
from app.domain.agents.core.agent_memory_ops import AgentMemoryOpsMixin
from app.domain.agents.core.agent_budget_guidance import AgentBudgetGuidanceMixin

if TYPE_CHECKING:
    from app.domain.ports.storage.tool_cache import IToolResultCache
    from app.domain.ports.storage.idempotent_tool_registry import IIdempotentToolRegistry
    from app.domain.observability.profiling.shell_call_profiler import ShellCallProfiler
    from app.domain.agents.tools.tool_result_archiver import ToolResultArchiver
    from app.domain.sessions.context.store import ContextStore
    from app.domain.agents.tools.tool_approval import ToolApprovalGate

logger = logging.getLogger(__name__)

# 单条user消息可携带的图片上限(多模态直发): 超出部分仅保留路径文本引用,
# 由LLM按附件决策树走视觉MCP工具路径;5张×~1600token估算在128K窗口下可控
_MAX_USER_IMAGES_PER_MESSAGE = 5


class BaseAgent(
    AgentLlmMixin,
    AgentStreamingMixin,
    AgentToolMixin,
    AgentToolMessageMixin,
    AgentInvokeMixin,
    AgentMemoryOpsMixin,
    AgentBudgetGuidanceMixin,
    ABC,
):
    """基础Agent智能体"""

    name: str = ""  # 智能体名字

    _system_prompt: str = ""  # 系统预设prompt

    _format: Optional[str] = None  # Agent的响应格式

    _retry_interval: float = 1.0  # 重试间隔

    _tool_choice: Optional[str] = None  # 强制选择工具

    _user_utterance: str = ""

    _metrics: Optional["MetricsCollector"] = None

    _budget_tracker: Optional["ToolBudgetTracker"] = None

    _shell_profiler: Optional["ShellCallProfiler"] = None

    _tool_approval_gate: Optional["ToolApprovalGate"] = None

    _TOOL_FAILURE_STREAK_LIMIT = 3

    _TOOL_LEVEL_FAILURE_STREAK_LIMIT = 4


    def __init__(
            self,
            uow_factory: Callable[[], IUnitOfWork],
            session_id: str,  # 会话id
            agent_config: AgentConfig,  # Agent配置
            llm: LLM,  # 语言模型协议
            json_parser: JSONParser,  # JSON输出解析器
            tools: List[BaseTool],  # 工具列表
            token_counter: Optional[TokenCounter] = None,  # token计数器(可选)
            context_window: int = 64000,  # 上下文窗口大小(token)
            tool_cache: Optional["IToolResultCache"] = None,  # 工具结果缓存(可选)
            tool_execution_config: Optional[ToolExecutionConfig] = None,  # 工具并行执行配置(可选)
            idempotent_registry: Optional["IIdempotentToolRegistry"] = None,  # 幂等工具调用去重注册表(可选)
            metrics_collector: Optional[MetricsCollector] = None,  # 可观测性指标收集器(可选)
            budget_tracker: Optional[ToolBudgetTracker] = None,  # Batch 39: 预算追踪器(方向2+3,可选)
            tool_result_archiver: Optional["ToolResultArchiver"] = None,  # 超长结果外置归档器(可选,None时等价现状)
            context_store: Optional["ContextStore"] = None,  # E4上下文分层句柄登记处(可选,None时引用退化为纯路径)
            tool_approval_gate: Optional["ToolApprovalGate"] = None,  # Q3工具审批门禁(可选,None时零行为变化)
    ) -> None:
        """构造函数，完成Agent的初始化"""
        self._uow_factory = uow_factory
        self._session_id = session_id
        self._agent_config = agent_config
        self._llm = llm
        self._memory: Optional[Memory] = None
        self._json_parser = json_parser
        self._tools = tools
        self._token_counter = token_counter
        self._context_window = context_window
        self._tool_cache = tool_cache  # 工具结果缓存,None时不启用缓存
        self._idempotent_registry = idempotent_registry  # 幂等工具调用去重注册表,None时不启用去重
        self._metrics = metrics_collector  # 可观测性指标收集器,None时不埋点
        self._budget_tracker = budget_tracker  # Batch 39: 预算追踪器,None时不启用预算观测
        self._tool_result_archiver = tool_result_archiver  # 超长结果归档器,None时纯截断(现状)
        self._context_store = context_store  # E4溢出句柄登记处,None时归档引用不含句柄语义
        self._tool_approval_gate = tool_approval_gate  # Q3审批门禁,None时(off)零行为变化
        # Batch 40 / 方向3: shell 调用画像器(记录每次 shell_execute 的调用模式,量化合并引导效果)
        from app.domain.observability.profiling.shell_call_profiler import ShellCallProfiler
        self._shell_profiler = ShellCallProfiler()
        # 批次45 shell_execute 频次引导已注入标志(每会话仅注入一次,防重复)
        self._shell_guidance_injected: bool = False
        # Batch 39 / 方向3: 策略切换追踪(记录上次预算超限的工具,用于检测LLM是否切换策略)
        self._last_exceeded_tool: Optional[str] = None
        # 会话级超时熔断: 记录会话开始时间戳,0表示不启用
        self._session_start_ts: float = 0.0
        # 工具按需装配: 当前步骤描述上下文,空串表示无上下文(走全量装配)
        # 由 ReActAgent.execute_step() 调用 set_step_context() 注入
        self._step_description: str = ""
        # E4 Thread链: 当前步骤id(归档句柄的source_step_id,跨轮/跨步骤可溯源)
        self._step_id: str = ""
        # 工具并行执行配置,默认关闭,启用时构建分类器与并发限制
        if tool_execution_config and tool_execution_config.enabled:
            self._concurrency_classifier = ToolConcurrencyClassifier(
                stateful_prefixes=tool_execution_config.stateful_tool_prefixes,
                stateful_names=tool_execution_config.stateful_tool_names,
                stateful_arg_keys=tool_execution_config.stateful_tool_arg_keys,
            )
            self._parallel_enabled = True
            self._max_concurrency = tool_execution_config.max_concurrency
            logger.info(
                f"Agent[{self.name}] enabled parallel tool execution, max concurrency: {self._max_concurrency}"
            )
        else:
            self._concurrency_classifier = None
            self._parallel_enabled = False
            self._max_concurrency = 1
        # 系统提示词在会话构建时按运行时配置渲染(平台名称可由后台DB覆盖)
        self._system_prompt = self._build_system_prompt()

    def _build_system_prompt(self) -> str:
        """构建系统提示词(子类可覆盖以注入运行时品牌名等配置)"""
        return type(self)._system_prompt

    @property
    def _llm_supports_images(self) -> bool:
        """LLM是否支持图像输入(多模态)

        安全访问_llm.supports_images: 测试mock未设置_llm时返回True(默认多模态),
        避免AttributeError破坏工具消息构建链路。
        supports_images=False时(如deepseek-v4-flash),工具结果截图不构建image_url块。
        """
        llm = getattr(self, "_llm", None)
        return getattr(llm, "supports_images", True)

    @property
    def _surface_thinking(self) -> bool:
        """是否推送思考事件(单一产品开关)

        增量事件(is_streaming=True)仅推SSE做实时进度反馈;聚合事件(is_final)
        落库持久化。产品决策(会话状态行): 规划器思考(含"始终思考"类模型在
        thinking_mode=off时返回的reasoning_content)同样持久化——前端将每轮
        首个思考块标题改写为"会话状态+执行时长"并在思考完成后折叠,
        其余思考块保持"已深度思考"语义不变。
        reasoning_content照常写入记忆,不影响工具调用场景的API回传契约。
        """
        return self._agent_config.stream_thinking

    def _build_user_message(self, query: str, images: Optional[List[str]] = None) -> Dict[str, Any]:
        """构建user消息,多模态场景附加image_url块

        守卫(与工具截图同源): 仅当LLM支持图像输入且images非空时构建content块列表,
        否则保持纯字符串content(非多模态LLM收到image_url会返回400,会话a34fcdc1教训)。
        生命周期与浏览器截图一致: 注入memory→LLM决策→evict_image_data驱逐→下步重注入。

        Args:
            query: 用户查询文本
            images: 压缩后的data URL列表(data:image/...;base64,...)
        """
        if not images or not self._llm_supports_images:
            return {"role": "user", "content": query}
        content: List[Dict[str, Any]] = [{"type": "text", "text": query}]
        appended = 0
        for url in images:
            if appended >= _MAX_USER_IMAGES_PER_MESSAGE:
                logger.warning(
                    f"Agent[{self.name}] user message images exceed limit "
                    f"({len(images)}>{_MAX_USER_IMAGES_PER_MESSAGE}), excess kept as text references only"
                )
                break
            if isinstance(url, str) and url.startswith("data:image"):
                content.append({"type": "image_url", "image_url": {"url": url}})
                appended += 1
        return {"role": "user", "content": content} if appended else {"role": "user", "content": query}

    def _get_available_tools(self) -> List[Dict[str, Any]]:
        """获取Agent所有可用的工具列表参数声明/Schema

        工具按需装配: 当 tool_filter_enabled=True 且已注入步骤描述时,
        基于步骤关键词过滤工具,降低单轮 token 消耗。过滤后工具数低于
        tool_filter_min_tools 时回退全量装配,保证 LLM 可用工具的最低数量。
        """
        available_tools = []
        # 工具 schema 跟随工作语言：执行期取上下文语言，规划期取当前提示词包语言
        language = active_language() or getattr(self, "_prompt_language", None)
        for tool in self._tools:
            available_tools.extend(tool.get_tools(language))

        # 工具按需装配
        if self._agent_config.tool_filter_enabled and self._step_description:
            filtered = self._filter_tools_by_context(available_tools)
            if len(filtered) >= self._agent_config.tool_filter_min_tools:
                return filtered
            # 过滤后工具数不足,回退全量装配(保证 LLM 选择空间)
            logger.debug(
                f"Agent[{self.name}] only {len(filtered)} tools after filtering, below threshold "
                f"{self._agent_config.tool_filter_min_tools}, falling back to full assembly"
            )
        return available_tools

    def set_step_context(self, description: str, step_id: str = "") -> None:
        """注入当前步骤描述上下文,供工具按需装配()使用

        由 ReActAgent.execute_step() 在执行步骤前调用,传入步骤描述。
        步骤执行完毕后应调用 reset_step_context() 清理,避免污染后续场景。

        Args:
            description: 当前步骤的描述文本,空串等价于清理上下文
            step_id: 当前步骤id(E4 Thread链溯源,随归档句柄登记)
        """
        self._step_description = description or ""
        self._step_id = step_id or ""
        self._force_included_tools: set = set()  # Batch 31: 每次设置上下文时重置强制包含集合

    def reset_step_context(self) -> None:
        """清理步骤上下文,恢复全量装配模式"""
        self._step_description = ""
        self._step_id = ""
        self._force_included_tools = set()  # Batch 31: 清理强制包含标记

    def force_include_tool(self, tool_name: str) -> None:
        """强制将指定工具加入当前步骤可用工具集(Batch 31, 非侵入式扩展)

        关键词过滤可能漏命中研究类步骤,此方法在步骤执行前
        强制注入指定工具(如deep_research),确保LLM可见。

        不侵入invoke循环: 仅扩展_filter_tools_by_context的过滤逻辑。

        Args:
            tool_name: 工具名称
        """
        if not hasattr(self, '_force_included_tools'):
            self._force_included_tools = set()
        self._force_included_tools.add(tool_name)

    # 工具关键词映射表: 工具包名 → 触发关键词列表
    # 命中任一关键词则装配该工具包的全部工具
    _TOOL_KEYWORD_MAP: Dict[str, List[str]] = {
        "file": ["文件", "读取", "写入", "上传", "下载", "保存", "加载",
                 "创建文件", "删除文件", "移动文件", "file", "read", "write",
                 "upload", "download", "save", "load", "csv", "excel",
                 "xlsx", "json", "yaml", "txt", "md"],
        "shell": ["shell", "命令", "执行", "脚本", "python", "bash", "terminal",
                  "终端", "命令行", "运行", "pip", "npm", "运行脚本", "代码执行"],
        # "search"关键词包随 search_web 恢复注册而重建(CA轮,2026-11-06):
        # 搜索类步骤按需装配 search_web;browser 包保留同组关键词作降级
        # 路径(需交互/验证码/预算尽时浏览器仍可用)
        "search": ["搜索", "search", "web_search", "查询", "检索", "网络搜索",
                   "联网", "搜索引擎", "深度研究", "deep_research", "调研",
                   "深度搜索", "深度分析", "深度调研", "深入研究", "综合研究",
                   "趋势研究", "全面分析", "多角度分析", "深度挖掘"],
        "browser": ["浏览器", "网页", "点击", "browser", "navigate", "web",
                    "page", "页面", "滚动", "screenshot", "截图", "登录网站",
                    "访问网站", "网页操作",
                    # 搜索类关键词同时保留在browser包: 搜索步骤常需进入
                    # 原始页面读全文(浏览器是search_web的伴生降级路径)
                    "搜索", "检索", "网络搜索", "联网", "调研", "研究",
                    "深度研究", "深度分析"],
        "skill": ["技能", "skill", "应用技能", "脚本技能", "执行技能"],
        "a2a": ["a2a", "远程agent", "远程智能体", "协作agent", "远程协作"],
        # MCP工具直接加载: 步骤涉及外部系统接口或专业领域能力时,
        # 装配全部MCP工具(以mcp_前缀匹配),由控制单轮token消耗
        "mcp": ["mcp", "导出", "export", "天气", "weather", "地图", "map",
                "位置", "location", "翻译", "translate", "汇率", "exchange",
                "图片识别", "ocr", "视觉", "vision", "语音", "speech",
                "视频", "video", "库存", "入库", "出库", "仓储",
                "订单", "order", "报表", "report", "客户", "customer",
                "商品", "product", "采购", "单据", "业务数据",
                "多模态", "multimodal", "amap", "高德"],
    }


    #     MCP工具直接加载,通过"mcp"关键词包按需装配
    _ALWAYS_ON_TOOLS: frozenset = frozenset({
        "message_ask_user",
    })


    def _filter_tools_by_context(self, all_tools: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """基于步骤描述关键词过滤工具列表()

        策略:
        1. _ALWAYS_ON_TOOLS 始终保留(交互兜底)
        2. 按工具包关键词命中过滤: 步骤描述包含某工具包关键词时,装配该包全部工具
        3. 未命中任何关键词的工具包: 仅保留 _ALWAYS_ON_TOOLS 中的工具

        MCP工具直接加载: 步骤命中"mcp"关键词包(导出/天气/地图/库存等)时,
        装配全部mcp_前缀工具,由LLM从schema中选择合适工具直接调用。

        Args:
            all_tools: 全量工具 Schema 列表

        Returns:
            过滤后的工具 Schema 列表
        """
        if not all_tools:
            return all_tools

        step_desc_lower = self._step_description.lower()
        # 1.检测命中的工具包
        matched_packages: set = set()
        for pkg_name, keywords in self._TOOL_KEYWORD_MAP.items():
            for kw in keywords:
                if kw.lower() in step_desc_lower:
                    matched_packages.add(pkg_name)
                    break

        # 2.无任何命中时返回空列表(由调用方决定是否回退全量)
        if not matched_packages:
            logger.debug(
                f"Agent[{self.name}] step description matched no tool keywords, filter result is empty"
            )
            return []

        # 3.按工具名前缀过滤: 命中工具包的工具保留,_ALWAYS_ON_TOOLS 始终保留
        # Batch 31: force_included_tools 中的工具也始终保留(研究类步骤兜底)
        force_included = getattr(self, '_force_included_tools', set())
        filtered: List[Dict[str, Any]] = []
        for tool_schema in all_tools:
            func = tool_schema.get("function", {}) if isinstance(tool_schema, dict) else {}
            tool_name = func.get("name", "")
            if not tool_name:
                continue
            # 基础工具或强制包含工具始终保留
            if tool_name in self._ALWAYS_ON_TOOLS or tool_name in force_included:
                filtered.append(tool_schema)
                continue
            # 按工具包前缀匹配(file_read → file, shell_execute → shell 等)
            # 批次 29 修复: 单工具包(包名=工具名,如 deep_research)需精确匹配,
            # 原代码 tool_name.startswith(f"{pkg_name}_") 对单工具包永远返回 False,
            # 导致 deep_research 工具在 启用时不被装配,LLM 完全看不到该工具。
            for pkg_name in matched_packages:
                if tool_name == pkg_name or tool_name.startswith(f"{pkg_name}_"):
                    filtered.append(tool_schema)
                    break

        logger.info(
            f"Agent[{self.name}] on-demand tool assembly: matched packages {sorted(matched_packages)}, "
            f"filtered tools={len(filtered)}/{len(all_tools)}"
        )
        return filtered

    def _get_tool(self, tool_name: str) -> BaseTool:
        """获取对应工具所在的工具集/包"""
        # 1.循环遍历所有工具包
        for tool in self._tools:
            # 2.判断工具包中是否存在该工具
            if tool.has_tool(tool_name):
                return tool

        raise ValueError(f"未知工具: {tool_name}")

    async def invoke(
            self,
            query: str,
            format: Optional[str] = None,
            tool_choice: Optional[str] = None,
            images: Optional[List[str]] = None,
    ) -> AsyncGenerator[BaseEvent, None]:
        """传递消息+响应格式调用程序生成异步迭代内容

        非流式：LLM 一次性返回完整 message，工具调用走 ToolEvent，
        最终答案走 MessageEvent(is_final=True)。

        Args:
            query: 用户查询文本
            format: 响应格式覆盖(None用Agent默认); tool_choice: 工具选择策略覆盖
            tool_choice: 临时覆盖Agent的tool_choice,用于强制工具调用场景
                         仅首次LLM调用生效,后续迭代不强制(让LLM自由决定是否继续调用)。
            images: 用户图片附件(data URL列表,可选)。仅多模态LLM生效,
                    附加在首条user消息content块中;非多模态LLM自动忽略(纯文本路径不变)。
        """
        # 1.需要判断下是否传递了format
        format = format if format else self._format

        # 2.调用语言模型获取响应内容(首次调用可强制工具选择)
        # 流式改造: 使用_stream_llm_invoke代替_invoke_llm+stream_thinking
        # 原伪流式: 阻塞等待LLM完整响应(15-20s) → 切片推送reasoning_content
        # 新真正流式: LLM生成过程中实时推送delta_reasoning(1-2s内首片到达)
        # _stream_llm_invoke内部完成思考推送+yield完整message,无需额外_stream_thinking
        message = None
        async for evt in self._stream_llm_invoke(
                [self._build_user_message(query, images)], format, tool_choice=tool_choice,
        ):
            if isinstance(evt, dict):
                message = evt
            else:
                yield evt

        # 3.循环遍历直到最大迭代次数
        max_iter = self._agent_config.max_iterations
        # 会话级超时熔断 — 记录起始时间戳,0表示不启用
        # 阈值计算与警告注入逻辑已提取到 _inject_budget_warnings
        if self._agent_config.session_timeout_seconds > 0 and self._session_start_ts == 0.0:
            self._session_start_ts = asyncio.get_event_loop().time()
        session_timeout_injected = False  # 防止重复注入强总结指令

        for iteration in range(max_iter):
            # 4.如果LLM响应为空或无工具调用则表示LLM生成了文本回答，这时候就是最终答案
            if not message or not message.get("tool_calls"):
                break

            # 5.执行工具调用: 并行启用且多工具时走3阶段并行路径,否则保持原串行路径
            batch = _ToolCallBatch()
            if self._parallel_enabled and len(message["tool_calls"]) > 1:
                async for evt in self._run_parallel_tool_calls(message["tool_calls"], batch):
                    yield evt
            else:
                async for evt in self._run_serial_tool_calls(message["tool_calls"], batch):
                    yield evt
            if batch.suspended:
                return

            # 重构: 迭代预算感知 + 会话超时熔断注入提取到 _inject_budget_warnings
            session_timeout_injected = self._inject_budget_warnings(
                iteration=iteration,
                tool_messages=batch.tool_messages,
                session_start_ts=self._session_start_ts,
                session_timeout_injected=session_timeout_injected,
            )

            # 14.所有工具都执行完成后，调用LLM获取汇总消息
            # 流式改造: 使用_stream_llm_invoke,实时推送工具执行后的思考内容
            # 形成「思考→工具→思考→工具→…→最终答案」完整决策链路透传
            message = None
            async for evt in self._stream_llm_invoke(batch.tool_messages):
                if isinstance(evt, dict):
                    message = evt
                else:
                    yield evt
        else:
            # 14.超过最大迭代次数 - 执行强制总结而非硬错误
            async for evt in self._handle_max_iterations():
                yield evt
            return

        # 16.在指定步骤内完成了迭代则返回最终答案消息事件
        # 最终答案走流式切片推送,前端先接收 is_streaming 增量,最后接收 is_final 完整内容写库
        # JSON 模式(_format="json_object")的 content 是 LLM 原始 JSON 输出,不切片
        async for evt in self._emit_final_answer(message):
            yield evt
