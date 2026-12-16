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

"""ReAct 执行 Agent。

按步骤循环执行思考、工具调用与观察，并在失败时按策略重试或降级。
"""
import asyncio
import logging
import re
from typing import Any, AsyncGenerator, Awaitable, Callable, Dict, List, Optional

from app.domain.sessions.models.event import (
    StepEventStatus,
    StepEvent,
    ToolEvent,
    MessageEvent,
    ErrorEvent,
    ToolEventStatus,
    WaitEvent,
    BaseEvent
)
from app.domain.files.models.file import File
from app.domain.sessions.models.message import Message
from app.domain.sessions.models.plan import Plan, Step, ExecutionStatus
from app.domain.agents.prompts.zh.react import REACT_SYSTEM_PROMPT
from app.core.features import (
    is_ask_user_options_enabled,
    is_reply_language_enabled,
    is_reply_language_guard_enabled,
)
from app.core.metrics.agent import AGENT_REPLY_LANGUAGE
from app.domain.agents.language import (
    AUTO_LANGUAGE,
    check_reply_language,
    language_display_name,
    pick_localized,
    reset_active_language,
    set_active_language,
    status_text,
    with_language_block,
)
from app.domain.agents.prompts.registry.packs import PromptPack, get_prompt_pack
from app.domain.agents.prompts.zh.system import SYSTEM_PROMPT
from app.domain.agents.tools.async_handle import (
    build_user_visible_wait_notice,
    is_async_suspend_result,
)
from app.domain.agents.core.agent_base import BaseAgent
from app.domain.agents.delivery.batch_verifier import verify_batch_completeness, get_consolidation_guidance
from app.domain.agents.delivery.tool_call_verifier import (
    build_missing_tool_error,
    is_pure_summary_step,
    step_references_remote_tools_only,
    step_requires_tool_call,
)
from app.domain.agents.delivery.deliverable_validator import evaluate_final_message
from app.domain.agents.delivery.delivery_json_sanitizer import (
    recover_message_payload,
    sanitize_delivery_json,
)

logger = logging.getLogger(__name__)

# 失败恢复策略常量
_MAX_RETRY_COUNT = 2  # 最大自动重试次数(不含首次执行)
_NON_RETRYABLE_ERROR_MARKERS = ("迭代超过最大迭代次数",)  # 不可重试的错误标记(会导致无限循环)

# summarize LLM调用有界等待与心跳(会话9843490e实锤):
# 非流式summarize调用挂死时读超时(300s)与任务无事件看门狗(300s)相等,
# 看门狗必先触发并以"任务执行超时"误杀任务,tenacity重试自愈永不及生效。
# 双防线: ①wait_for总上界严格小于看门狗(留前置阶段耗时裕量),超时走
# ErrorEvent→flow层步骤结果兜底交付而非用户可见超时报错;
# ②progress_notifier周期心跳重置看门狗计时器(复用ShellTool进度发布器契约,
# 前置沙箱扫描等阶段耗时较长时同样免于误杀)。
_SUMMARIZE_LLM_TIMEOUT_SECONDS = 240
_SUMMARIZE_HEARTBEAT_SECONDS = 30

# 最终交付语言纠偏: 单次重写超时与指令(缺省关闭,开启后才产生额外LLM调用)
_GUARD_TIMEOUT_SECONDS = 60
_GUARD_REWRITE_INSTRUCTION = {
    "zh": (
        "请把下面的最终回复改写为中文。保持事实、结构、链接、文件名与数字完全不变，"
        "只输出改写后的正文，不要解释：\n\n{text}"
    ),
    "en": (
        "Rewrite the final reply below in English. Keep all facts, structure, links, "
        "file names and numbers unchanged. Output only the rewritten text, no explanation:\n\n{text}"
    ),
}

# 强制轮首个工具调用约定(会话c45ea72c体验回归):
# 强制轮按请求关闭思考(thinking=disabled)以启用tool_choice="required",
# 思考流缺席导致用户视角"无任何输出、工具直接开跑"。
# required仅保证"有工具调用",首个调用对象可被引导指定:
# 约定首个调用为message_notify_user先行简报,恢复可见的过程叙述。
_FORCE_ROUND_NARRATION_ZH = (
    "**首个工具调用约定**：本次执行的第一个工具调用必须是 message_notify_user，"
    "先用一两句话向用户简报当前进度与接下来的动作，随后再继续调用其他工具完成任务。"
)
_FORCE_ROUND_NARRATION_EN = (
    "**First tool call convention**: the first tool call in this execution MUST be "
    "message_notify_user. Briefly tell the user the current progress and what you are "
    "about to do in one or two sentences, then continue calling other tools to finish the task."
)


# 研究类步骤关键词(比 _TOOL_KEYWORD_MAP["deep_research"] 更宽泛,召回优先)
# 新增"研究"/"分析"独立词,覆盖"研究AI趋势"/"分析市场数据"等措辞偏差场景
# 误判代价仅为多装配一个工具(token开销微增),漏判代价是deep_research不可见
_RESEARCH_KEYWORDS: tuple = (
    "深度研究", "deep_research", "调研", "深度搜索", "深度分析",
    "深度调研", "深入研究", "综合研究", "趋势研究", "全面分析",
    "多角度分析", "深度挖掘", "research", "deep search",
    "研究", "分析",  # 扩展: 独立词召回
)

# 专业能力关键词默认值(外置): 当AgentConfig未提供special_capability_keywords时使用
# 与AgentConfig.special_capability_keywords默认值保持一致,保证向后兼容
_DEFAULT_SPECIAL_CAPABILITY_KEYWORDS: tuple = (
    # 多模态能力
    "图片", "图像", "多模态", "ocr", "语音", "视频", "视觉",
    "image", "vision", "speech", "video",
    # 专业领域服务(通用能力类别,非特定供应商,通常由MCP工具提供)
    "天气", "weather", "地图", "map", "位置", "location",
    "翻译", "translate", "汇率", "exchange",
)

# 内置工具与能力标记(步骤已指定时跳过MCP调用引导,避免与内置工具优先原则冲突)
# 与 TOOL_SELECTION_GUIDE_ZH / BUILT_IN_CAPABILITY_ZH 提示词对齐:
#   - 内置研究/搜索工具直接可用,无需额外注入MCP调用引导
#   - 内置编程能力库由沙箱预装,走 shell_execute,非 MCP 专业能力
#   - 已知 MCP 工具名(含 mcp_ 前缀)说明规划阶段已确认工具存在,跳过引导
# 设计动机: AI 趋势研究步骤"使用 deep_research 研究...多模态/视觉方向"中,
# "多模态/视觉"命中专业能力关键词,误注入"必须优先使用MCP工具",
# 与步骤已指定的内置工具 deep_research 冲突,导致 LLM 困惑空转(见 思考.md)。
_BUILT_IN_TOOL_MARKERS: tuple = (
    # 内置研究/搜索工具(步骤已指定时,该能力无需 MCP 调用引导)
    "deep_research", "search_web",
    # 内置编程能力库(沙箱预装,走 shell_execute,非 MCP 专业能力)
    "python-docx", "openpyxl", "python-pptx", "pdfplumber", "reportlab",
    "pandas", "numpy", "matplotlib", "seaborn", "scipy", "scikit-learn",
    "pillow", "beautifulsoup4", "requests",
)
_MCP_TOOL_NAME_PREFIX: str = "mcp_"  # 已知 MCP 工具名前缀,规划阶段已确认,跳过调用引导

# 提问文本识别: 检测文本是否为真正的提问而非声明性通知
# 防御LLM误用message_ask_user发送声明性文本(如"已完成图片识别与天气查询"),
# 导致会话永久卡在WAITING状态(用户无问题可回复)
# 中文提问标志词:疑问语气词+疑问代词+请求输入指令
_ZH_QUESTION_MARKERS: tuple = (
    "吗", "呢", "啥", "么",  # 疑问语气词
    "什么", "怎么", "怎样", "如何", "是否", "能否", "能不能",  # 疑问代词/副词
    "哪个", "哪些", "哪里", "哪儿", "多少", "为什么", "为何", "谁", "何时",  # 疑问代词
    "是不是", "对吗", "行吗", "可以吗", "好不好",  # 正反问句
    "请输入", "请提供", "请选择", "请确认", "请告诉我", "请回复", "请说明",  # 请求输入指令
    "需要您", "请问您", "麻烦您", "希望您",  # 礼貌请求输入
)
# 英文提问标志词(用词边界匹配避免误匹配如"whatever"包含"what")
_EN_QUESTION_PATTERN: re.Pattern = re.compile(
    r'\b(what|how|why|when|where|who|which|whose|whom|'
    r'could you|would you|can you|do you|are you|is it|'
    r'should|may i|shall|please enter|please provide|'
    r'please select|please confirm|please tell|please reply)\b',
    re.IGNORECASE,
)


def _is_likely_question(text: str) -> bool:
    """检测文本是否为提问而非声明性通知

    通过提问标志词和问号标点判断,覆盖中英文常见提问模式。
    用于防御LLM误用message_ask_user发送声明性通知(如"已完成xxx查询"),
    导致会话永久卡在WAITING状态(会话93b442bd根因)。

    判定逻辑(任一命中即为提问):
    1. 包含问号(最可靠信号)
    2. 包含中文提问标志词
    3. 匹配英文提问标志词模式

    Args:
        text: message_ask_user的text参数

    Returns:
        True表示文本是提问,应触发WaitEvent等待用户回复
        False表示文本是声明性通知,应跳过WaitEvent继续执行
    """
    if not text:
        return False
    text = text.strip()
    if not text:
        return False
    # 1. 问号判定(最可靠)
    if "？" in text or "?" in text:
        return True
    # 2. 中文提问标志词判定
    if any(marker in text for marker in _ZH_QUESTION_MARKERS):
        return True
    # 3. 英文提问标志词模式匹配
    if _EN_QUESTION_PATTERN.search(text):
        return True
    return False


_MAX_ASK_OPTIONS = 6


def _normalize_ask_options(raw: Any) -> List[str]:
    """规范化 message_ask_user 的候选答案

    兼容 LLM 传入单个字符串或字符串数组；去空、去重并限制数量，
    避免脏参数直接进入前端选择列表。

    Args:
        raw: 工具参数中的 options 原始值

    Returns:
        规范化后的候选答案列表（无有效项时为空列表）
    """
    if isinstance(raw, str):
        raw = [raw]
    if not isinstance(raw, list):
        return []
    options: List[str] = []
    seen: set[str] = set()
    for item in raw:
        if not isinstance(item, str):
            continue
        text = item.strip()
        if not text or text in seen:
            continue
        seen.add(text)
        options.append(text)
        if len(options) >= _MAX_ASK_OPTIONS:
            break
    return options


def _build_ask_message(ask_text: str, raw_options: Any) -> MessageEvent:
    """构造反问消息事件

    Args:
        ask_text: 提问正文
        raw_options: 工具参数中的候选答案原始值

    Returns:
        带 ``is_ask`` 标记的助手消息；开关关闭时候选答案恒为空
    """
    ask_options = (
        _normalize_ask_options(raw_options) if is_ask_user_options_enabled() else []
    )
    return MessageEvent(
        role="assistant",
        message=ask_text,
        is_ask=True,
        ask_options=ask_options,
    )


# 跟进询问检测(防御message_ask_user误用导致WAITING卡死)
# LLM在任务结果获取后(如天气查询完成),偶发用message_ask_user询问
# "是否需要进一步了解?"/"还需要其他帮助吗?"等跟进问题。这类询问
# 虽然是真实的提问(含问号/疑问词),但不属于"任务无法继续除非用户回答"
# 的场景,会导致会话永久卡在WAITING状态(用户不回复则无法继续)。
# 检测到跟进询问时跳过WaitEvent,让LLM继续执行直接交付结果。
_FOLLOWUP_INQUIRY_PATTERNS: tuple = (
    # "进一步"类跟进
    "进一步了解", "进一步的信息", "进一步的查询", "进一步的分析",
    "更详细的信息", "更详细的", "更多详情", "更多信息",
    # "其他帮助"类跟进
    "其他帮助", "其他问题", "其他需求", "其他事项",
    "还有什么", "还有其他", "还需要其他",
    # "需要我"类跟进
    "需要我为您", "需要我帮", "需要我提供",
    "可以为您做", "还能帮您",
    # "是否需要"类跟进(任务完成后)
    "是否需要进一步", "是否需要更多", "是否需要更详细",
    "是否需要其他", "是否还需要",
    # 英文跟进
    "need more", "need further", "need any other",
    "anything else", "can i help you with anything",
    "would you like more",
)


def _is_followup_inquiry(text: str) -> bool:
    """检测文本是否为任务完成后的跟进询问

    跟进询问特征:任务结果已获取后,LLM追问用户"是否需要进一步了解"等。
    这类询问虽是真实提问,但不属于"任务无法继续除非用户回答"的场景,
    会导致会话永久卡在WAITING状态。

    Args:
        text: message_ask_user的text参数

    Returns:
        True表示是跟进询问,应跳过WaitEvent让LLM继续执行
        False表示不是跟进询问,可能是合法的需要用户回答的问题
    """
    if not text:
        return False
    text_lower = text.strip().lower()
    if not text_lower:
        return False
    return any(pattern in text_lower for pattern in _FOLLOWUP_INQUIRY_PATTERNS)


class ReActAgent(BaseAgent):
    """基于ReAct架构的执行Agent"""
    name: str = "react"
    _system_prompt: str = SYSTEM_PROMPT + REACT_SYSTEM_PROMPT
    # 当前系统提示词使用的语言包，避免每轮重复拼接大段提示词
    _prompt_language: Optional[str] = None
    # 技能索引提示词（构造期与切换语言包时统一追加，避免包切换丢弃技能索引）
    _skills_prompt: str = ""
    _format: str = "json_object"  # format控制的是content、工具调用控制的是tool_calls两者不冲突

    def _build_system_prompt(self) -> str:
        """会话构建时渲染提示词(平台名称可由后台DB覆盖, 无需重启进程)"""
        from app.domain.agents.prompts.zh.system import render_system_prompt_full
        return render_system_prompt_full() + REACT_SYSTEM_PROMPT

    def _apply_prompt_pack(self, language: Optional[str]) -> PromptPack:
        """按工作语言切换系统提示词并返回对应提示词包

        Args:
            language: 工作语言；``None`` 表示开关关闭，固定中文包

        Returns:
            本次执行使用的提示词包
        """
        if language is None:
            # 开关关闭：不重建系统提示词，保持构造期渲染结果与改造前一致
            return get_prompt_pack("zh")
        desired = language
        pack = get_prompt_pack(desired)
        if self._prompt_language != desired:
            self._system_prompt = pack.system_full() + pack.react_system
            if self._skills_prompt:
                self._system_prompt += "\n\n" + self._skills_prompt
            self._prompt_language = desired
        return pack

    def _build_summarize_query(self, files_text: str, language: Optional[str]) -> str:
        """构建汇总 query 并切换提示词包

        Args:
            files_text: 交付文件列表文本
            language: 工作语言

        Returns:
            带语言块的汇总 query
        """
        enabled = is_reply_language_enabled()
        pack = self._apply_prompt_pack(language if enabled else None)
        query = pack.summarize.format(files=files_text)
        return with_language_block(query, language if enabled else None)

    def _record_reply_language(self, language: str, result: str) -> None:
        """记录最终交付语言判定结果（指标异常不阻断交付）"""
        try:
            AGENT_REPLY_LANGUAGE.labels(language=language, result=result).inc()
        except Exception:
            pass

    async def _guard_final_text(self, text: str, language: Optional[str]) -> str:
        """最终交付语言纠偏（缺省关闭，开启且不符时最多重写一次）

        Args:
            text: 最终交付正文
            language: 工作语言

        Returns:
            原文或重写后的正文；重写失败一律保留原文
        """
        if not language or language == AUTO_LANGUAGE:
            return text
        if check_reply_language(language, text):
            if is_reply_language_guard_enabled():
                self._record_reply_language(language, "match")
            return text
        self._record_reply_language(language, "mismatch")
        if not is_reply_language_guard_enabled():
            logger.warning(f"Final delivery language does not match working language ({language}); correction switch disabled, keeping original text")
            return text
        try:
            rewritten = await asyncio.wait_for(
                self._rewrite_final_text(text, language),
                timeout=_GUARD_TIMEOUT_SECONDS,
            )
        except Exception as e:
            logger.warning(f"Failed to correct final delivery language, keeping original text: {e}")
            self._record_reply_language(language, "rewrite_failed")
            return text
        rewritten = (rewritten or "").strip()
        if rewritten and check_reply_language(language, rewritten):
            logger.info(f"Final delivery language corrected to {language} ({len(rewritten)} chars)")
            self._record_reply_language(language, "rewritten")
            return rewritten
        self._record_reply_language(language, "rewrite_failed")
        return text

    async def _rewrite_final_text(self, text: str, language: str) -> str:
        """按目标语言重写最终交付正文（仅纠偏开启时调用）"""
        instruction = _GUARD_REWRITE_INSTRUCTION.get(language, _GUARD_REWRITE_INSTRUCTION["en"])
        response = await self._invoke_llm(
            [{"role": "user", "content": instruction.format(text=text)}],
            format=None,
            tools_enabled=False,
        )
        return (response.get("content") or "").strip()

    async def execute_step(self, plan: Plan, step: Step, message: Message) -> AsyncGenerator[BaseEvent, None]:
        """根据传递的消息+规划+子步骤，执行相应的子步骤(含失败自动重试)

        工具按需装配: 执行步骤前注入步骤描述上下文,步骤完成后清理上下文。
        通过 try/finally 保证异常退出时也能清理,避免污染后续 PlannerAgent.invoke()
        的工具装配(PlannerAgent 始终使用全量工具构建摘要,不应受步骤上下文影响)。

        失败恢复策略:
        1. 步骤FAILED且错误可重试(非迭代溢出)时,自动重试,上限_Max_RETRY_COUNT次
        2. 重试时在query中注入失败原因,引导LLM尝试替代方案
        3. 迭代溢出或重试耗尽后返回失败,交由Planner决策恢复策略
        4. 首次执行未调用任何工具时,注入引导提示重试一次(工具调用保障)

        Args:
            plan: 计划
            step: 步骤
            message: 消息内容
        """
        # 按工作语言切换提示词包（同一任务内 plan.language 不变，切换只发生一次）
        self._apply_prompt_pack(plan.language if is_reply_language_enabled() else None)
        # 执行上下文工作语言：供工具层无参渲染提示/引导文案
        language_token = set_active_language(
            plan.language if is_reply_language_enabled() else None
        )
        # 注入步骤描述上下文,供 _get_available_tools() 按需过滤;
        # step_id 同步注入(E4 Thread链: 归档句柄记录来源步骤,支撑跨步骤句柄溯源)
        self.set_step_context(step.description, step_id=step.id)
        # 同步合并引导激活状态到 ShellCallProfiler(方向3量化修复)
        # _build_execution_query 内 get_consolidation_guidance 会注入合并引导,
        # 此处同步画像器标志,使 guidance_triggered 指标真实反映引导是否实际注入,
        # 修复此前 set_guidance_active 未被调用导致 guidance_triggered 恒为 False 的缺陷
        if self._shell_profiler is not None:
            self._shell_profiler.set_guidance_active(
                bool(get_consolidation_guidance(
                    step.description,
                    plan.language if is_reply_language_enabled() else None,
                ))
            )
        # 研究类步骤强制装配 deep_research 工具(关键词漏命中兜底)
        self._ensure_research_tool_assembled(step.description)
        # 按需补装: MCP相关步骤执行前, 对启动检查被剔除的慢服务再做一次有界等待
        await self._ensure_pending_mcp_tools(step.description)
        try:
            async for event in self._execute_step_impl(plan, step, message):
                yield event
        finally:
            reset_active_language(language_token)
            # 清理步骤上下文,避免污染后续 PlannerAgent.invoke() 调用
            self.reset_step_context()
            # 重置合并引导激活状态,避免污染后续步骤的 shell 调用画像
            if self._shell_profiler is not None:
                self._shell_profiler.set_guidance_active(False)

    def _ensure_research_tool_assembled(self, step_description: str) -> None:
        """研究类步骤强制装配 deep_research 工具(, 兜底)

        关键词过滤可能因措辞偏差漏命中研究类步骤(如步骤命中"搜索"
        但用户实际需要深度研究),导致 deep_research 被过滤掉。此方法在
        步骤执行前检测研究意图,强制注入 deep_research 到可用工具集。

        非侵入式: 仅扩展 _filter_tools_by_context 的保留逻辑,不改 invoke 循环。
        幂等: force_include_tool 使用集合存储,重复调用无副作用。

        注: 搜索工具下线后 deep_research 不在工具列表,此调用为无害空转
        (保留机制与单测;研究类步骤的关键词已并入browser包装配浏览器)。
        """
        desc_lower = step_description.lower()
        if not any(kw in desc_lower for kw in _RESEARCH_KEYWORDS):
            return  # 非研究类步骤不干预
        self.force_include_tool("deep_research")

    async def _ensure_pending_mcp_tools(self, step_description: str) -> None:
        """按需补装: MCP相关步骤执行前,补等启动检查被剔除的慢服务

        启动检查每服务只给5秒,超时服务转入后台建连并从本轮工具集剔除。
        这里仅在步骤真正涉及MCP能力时再等一个有界窗口(总量由MCPTool的
        等待预算约束),就绪后工具即时合并进可用工具集,同一会话后续调用
        可直接命中;与MCP无关的步骤零等待成本。
        """
        if not step_description:
            return
        desc_lower = step_description.lower()
        keywords = list(self._TOOL_KEYWORD_MAP.get("mcp", ()))
        keywords += list(
            getattr(self._agent_config, "special_capability_keywords", None) or ()
        )
        if _MCP_TOOL_NAME_PREFIX not in desc_lower and not any(
            kw.lower() in desc_lower for kw in keywords
        ):
            return
        for tool in self._tools:
            if getattr(tool, "name", "") != "mcp":
                continue
            ensure_pending = getattr(tool, "ensure_pending_tools", None)
            if ensure_pending is None:
                continue
            try:
                await ensure_pending()
            except asyncio.CancelledError:
                raise
            except Exception as e:
                logger.warning(f"Failed to load MCP tools on demand (ignored, continuing step execution): {e}")

    async def _execute_step_impl(self, plan: Plan, step: Step, message: Message) -> AsyncGenerator[BaseEvent, None]:
        """execute_step 的实际实现(原逻辑)

        由 execute_step 包装器调用,负责步骤执行的核心逻辑(含失败重试)。
        拆分为包装器+实现方法是为了让上下文管理(set/reset_step_context)
        与业务逻辑解耦,保证 try/finally 的可靠性。

        进度状态扩展:
        - 维护步骤内工具调用计数器,每次工具 CALLED 后产出进度事件
        - 进度估算公式 _estimate_step_progress:前几次工具调用快速推进,
          后续渐近收敛(避免无限接近100误导用户认为即将完成)
        - 失败重试时不重置计数器(累计推进,反映已完成的工具调用)
        """
        # 步骤内用户可见文案(进度/降级/失败)按计划工作语言渲染(关闭态为None)
        language = plan.language if is_reply_language_enabled() else None
        # 1.构建初始执行query
        # 外置: 专业能力关键词从AgentConfig注入,运维可通过config.yaml调整
        # 晋升状态按步骤重置: 仅本步骤的末步结果可晋升为最终答案
        self._promoted_final_answer = None
        query = ReActAgent._build_execution_query(
            plan, step, message,
            special_capability_keywords=self._agent_config.special_capability_keywords,
        )
        # E3异步工具事件化: 开关开启时注入长任务异步发起+挂起唤醒契约引导
        # (默认false不注入,query与改造前字节级一致)
        if getattr(self._agent_config, "async_tool_enabled", False):
            from app.domain.agents.prompts.fragments import (
                ASYNC_TOOL_GUIDE_ZH,
                ASYNC_TOOL_GUIDE_EN,
            )
            query = f"{query}{pick_localized(ASYNC_TOOL_GUIDE_ZH, ASYNC_TOOL_GUIDE_EN, language)}"
        # 多模态直发: 用户图片附件以data URL随每步执行注入user消息
        # (BaseAgent.invoke内按_llm_supports_images守卫,非多模态LLM自动降级纯文本)
        image_urls = [img.data_url for img in message.images if img.data_url]

        # 2.更新步骤的执行状态为运行中并返回Step事件
        step.status = ExecutionStatus.RUNNING
        yield self._make_step_event(step, StepEventStatus.STARTED, progress=0)

        # 3.执行(含自动重试循环)
        # 工具调用计数器(步骤级累计,重试不重置)
        tool_call_count = 0
        no_tool_retry_done = False  # 首次无工具调用重试标志(仅重试一次)
        force_tool_choice = None  # 重试时强制工具选择(多模态步骤LLM在JSON模式下不产出tool_calls时使用)
        # 工具调用幻觉防护: 步骤级工具调用跟踪(跨重试累计)
        # 用于重试后仍无工具调用时,对动作类步骤强制标记 FAILED,拒绝 LLM 幻觉结果
        step_tool_called = False
        # 进度去重: 跟踪上次产出的进度值,避免 progress 触顶后产出冗余 StepEvent
        # 长步骤(如130次工具调用)在 progress 达到上限(90%)后,每次工具 CALLED 都会
        # 产出相同 progress 的冗余事件,污染 SSE 流并造成 DB 持久化冗余。
        # 去重后仅产出进度变化事件,同时用于 FAILED 事件保持上次进度(避免进度条回退)。
        last_progress = 0
        while True:
            should_retry = False
            tool_called = False  # 跟踪本次执行是否调用了任何工具
            # format与tool_choice协同: 强制工具调用时覆盖format为text,
            # 解除json_object内容约束(该约束与tool_choice=required冲突,
            # 导致LLM倾向返回JSON content而非tool_calls,会话c4f138b6暴露)。
            # 非强制时format=None回退到Agent默认(json_object),保持步骤结果JSON解析。
            retry_format = "text" if force_tool_choice else None
            async for event in self.invoke(
                    query, format=retry_format, tool_choice=force_tool_choice, images=image_urls,
            ):
                if isinstance(event, ToolEvent):
                    tool_called = True
                    step_tool_called = True  # 步骤级累计(跨重试),用于幻觉防护门禁
                    if event.function_name == "message_ask_user":
                        # 提取提问文本,防御空文本调用(流式改造后LLM偶发产生空参数tool_call)
                        ask_text = (event.function_args.get("text") or "").strip()
                        if event.status == ToolEventStatus.CALLING:
                            if ask_text:
                                # is_ask=True: 前端豁免"执行期中间正文收纳",提问必须
                                # 显示在主时间线(收纳进步骤卡小字会致WAITING看不到问题)
                                # 候选答案仅在开关开启时透传, 关闭态事件与改造前一致
                                yield _build_ask_message(
                                    ask_text,
                                    event.function_args.get("options"),
                                )
                            else:
                                # 空文本调用不产出MessageEvent,避免空消息污染事件流
                                logger.warning(
                                    f"Step [{step.id}] message_ask_user called with empty text, "
                                    f"skipping message output (args: {event.function_args})"
                                )
                        elif event.status == ToolEventStatus.CALLED:
                            if ask_text and _is_likely_question(ask_text):
                                # 跟进询问检测(防御WAITING卡死)
                                # LLM在任务结果获取后偶发追问"是否需要进一步了解?"等,
                                # 虽是真实提问但不属于"任务无法继续除非用户回答"的场景,
                                # 会导致会话永久卡在WAITING。检测到跟进询问时跳过WaitEvent。
                                if _is_followup_inquiry(ask_text):
                                    logger.warning(
                                        f"Step [{step.id}] message_ask_user completed with follow-up inquiry text, "
                                        f"skipping WaitEvent to prevent WAITING deadlock"
                                        f"(text: {ask_text[:100]})"
                                    )
                                    continue
                                # 正常路径:有提问文本且语义为提问时进入WAITING等待用户回复
                                yield WaitEvent(reason=ask_text)
                                return
                            # 防御性修复: 空文本或声明性文本时不yield WaitEvent
                            # 根因1: 流式改造后,LLM偶发产生空参数的message_ask_user tool_call,
                            #        参数JSON解析失败降级为空字典{},导致text缺失。
                            # 根因2: LLM语义误用message_ask_user发送声明性通知(如"已完成图片识别与天气查询"),
                            #        而非真正的提问(会话93b442bd根因)。声明性文本不需要用户回复,
                            #        若yield WaitEvent,会话将因无问题内容而永久卡死。
                            # 修复: 跳过WaitEvent,让invoke循环继续,LLM将收到工具结果并重新生成响应。
                            logger.warning(
                                f"Step [{step.id}] message_ask_user completed with non-question text, "
                                f"skipping WaitEvent to prevent session deadlock"
                                f"(text: {ask_text[:100] if ask_text else 'empty'})"
                            )
                        # 仅message_ask_user工具跳过后续yield(已转换为Message/Wait事件)
                        continue
                    if event.function_name == "message_notify_user":
                        # 简报气泡化(会话b12c0b40体验回归): notify本质是agent向用户说话,
                        # 原透传为步骤内工具卡片(裸灰字文本),与工具执行混排后用户视角
                        # "LLM未输出任何说明就直接调用工具"。对齐message_ask_user同款
                        # 转换模式: CALLING时把简报文本转为MessageEvent聊天气泡,工具
                        # 事件不再下发;空文本不产出气泡(空壳卡片无信息量)。
                        # tool_called已在上方置位: 先行简报即视为已调用工具,不影响
                        # "首次未调用工具重试"判定;CALLED不再计入工具进度(简报非业务动作)。
                        notify_text = (event.function_args.get("text") or "").strip()
                        if event.status == ToolEventStatus.CALLING:
                            if notify_text:
                                yield MessageEvent(role="assistant", message=notify_text)
                            else:
                                logger.warning(
                                    f"Step [{step.id}] message_notify_user called with empty text, "
                                    f"skipping notification bubble output (args: {event.function_args})"
                                )
                        # CALLING/CALLED均不下发工具事件: 简报以聊天气泡呈现
                        continue
                    # 工具调用完成(CALLED)时产出进度事件,让前端展示步骤进度
                    # 仅对实际工具执行(非 message_ask_user/message_notify_user)计数,
                    # 避免询问/通报类交互误推进度
                    if event.status == ToolEventStatus.CALLED:
                        # E3异步工具事件化: task_wait返回挂起标记 → 步骤转ASYNC_WAITING,
                        # 会话进入WAITING(复用既有续接链路),后台任务完成事件回流后
                        # 由SessionWakeService自动唤醒续接;用户无需回复(显式提示防误解)
                        if event.function_name == "task_wait" and is_async_suspend_result(
                                event.function_result,
                        ):
                            task_id = ""
                            if isinstance(event.function_result.data, dict):
                                task_id = str(event.function_result.data.get("task_id") or "")
                            yield event  # 透传工具事件(前端展示挂起说明)
                            yield self._make_step_event(
                                step, StepEventStatus.ASYNC_WAITING,
                                message=pick_localized(
                                    "等待后台任务完成,完成后自动继续执行",
                                    "Waiting for the background task to finish; execution resumes automatically when it completes.",
                                    plan.language if is_reply_language_enabled() else None,
                                ),
                            )
                            wait_notice = build_user_visible_wait_notice(
                                [{"task_id": task_id}] if task_id else [],
                            )
                            yield MessageEvent(
                                role="assistant",
                                message=wait_notice,
                            )
                            yield WaitEvent(
                                async_handles=[{"task_id": task_id}] if task_id else [],
                                reason=wait_notice,
                            )
                            return
                        # 登录态失效守卫: 业务MCP返回未登录/登录已过期 → 通知用户重新登录并挂起任务。
                        # 复用WAITING续接范式(ask_user同路径): 用户重新登录后发消息续接,
                        # 任务从当前步骤继续;MCP工具随任务结束已清理,续接时重建连接
                        # 自动注入重新登录后的新凭证,无需手动刷新凭据。
                        if getattr(event.function_result, "auth_expired", False):
                            result = event.function_result
                            server = result.data.get("_server") if isinstance(result.data, dict) else None
                            step_language = plan.language if is_reply_language_enabled() else None
                            server_hint = pick_localized(
                                f"(MCP服务: {server})" if server else "",
                                f"(MCP server: {server})" if server else "",
                                step_language,
                            )
                            yield event  # 透传工具失败详情(前端工具卡片展示原始错误)
                            yield MessageEvent(
                                role="assistant",
                                message=pick_localized(
                                    f"检测到业务系统登录状态已过期{server_hint},任务已暂停。"
                                    f"请重新登录系统后发送任意消息(如\"继续\"),"
                                    f"我将恢复任务并自动重试该操作。",
                                    f"The business system login has expired{server_hint}; the task "
                                    f"is paused. Log in again and send any message (e.g. \"continue\"); "
                                    f"I will resume the task and retry the operation automatically.",
                                    step_language,
                                ),
                            )
                            yield WaitEvent(
                                reason=pick_localized(
                                    "业务系统登录状态已过期,需重新登录后继续",
                                    "The business system login has expired; log in again to continue",
                                    step_language,
                                ),
                            )
                            return
                        tool_call_count += 1
                        progress = ReActAgent._estimate_step_progress(tool_call_count)
                        # 进度去重: progress 值未变化时不产出新 StepEvent
                        # 长步骤在 progress 触顶(如90%)后,后续工具调用的 progress 不变,
                        # 跳过冗余事件产出,减少 SSE 推送和 DB 持久化负担
                        if progress != last_progress:
                            last_progress = progress
                            yield self._make_step_event(
                                step, StepEventStatus.STARTED,
                                progress=progress,
                                message=pick_localized(
                                    f"执行中(已完成{tool_call_count}次工具调用)",
                                    f"Running ({tool_call_count} tool calls completed)",
                                    language,
                                ),
                            )
                    # 其他ToolEvent fall through到yield event,供前端展示工具调用详情
                elif isinstance(event, MessageEvent) and not getattr(event, "is_thinking", False):
                    # 改进A: is_thinking 守卫 — 思考事件透传到末尾 yield event,不被解析为 Step JSON
                    # 工具调用保障: 首次未调用工具时注入引导重试一次
                    # 豁免场景: 纯总结呈现类步骤(整理已有数据并回复用户)无需调用工具,直接接受结果
                    # 判定优先级: Planner结构化step_type > 关键词启发式(三层判定引擎)
                    if not tool_called and not no_tool_retry_done:
                        if is_pure_summary_step(step.description, step.step_type):
                            # 纯总结呈现类步骤: 前序步骤已获取数据,本步骤仅需整理呈现,无需重复调用工具
                            logger.info(
                                f"Step [{step.id}] pure summary/presentation step called no tools, retry exempted and result accepted directly"
                            )
                        elif step_references_remote_tools_only(step.description):
                            # 远程调用类步骤收敛豁免: 注入条件性引导重试,但不强制tool_choice
                            # 生产92f6e9d6回归实证: 前序步骤已完成导出+轮询+下载,冗余的
                            # "轮询查询任务状态"远程步骤LLM依据前序上下文直接作答属正常收敛;
                            # 强制tool_choice=required迫使LLM重复轮询同一MCP工具。
                            # 条件式引导保留防偷懒语义: 数据已齐→直接呈现;数据不足→仍需调用远程工具。
                            logger.info(
                                f"Step [{step.id}] remote-call step called no tools, "
                                f"injecting conditional convergence guidance retry (no forced tool_choice)"
                            )
                            no_tool_retry_done = True
                            query = ReActAgent._build_execution_query(
                                plan, step, message,
                                special_capability_keywords=self._agent_config.special_capability_keywords,
                            ) + ReActAgent._build_remote_convergence_guidance(
                                plan.language if is_reply_language_enabled() else None
                            )
                            # 保持force_tool_choice=None: 收敛作答合法,强制会迫使重复轮询远程系统
                            should_retry = True
                            break
                        else:
                            logger.info(f"Step [{step.id}] first execution called no tools, injecting guidance retry and forcing tool call")
                            no_tool_retry_done = True
                            query = ReActAgent._build_execution_query(
                                plan, step, message,
                                special_capability_keywords=self._agent_config.special_capability_keywords,
                            ) + ReActAgent._build_no_tool_retry_guidance(
                                step.description, self._agent_config.special_capability_keywords,
                                plan.language if is_reply_language_enabled() else None,
                            )
                            # 重试时强制tool_choice="required"确保产出tool_calls
                            # LLM在json_object模式下倾向输出JSON content而非tool_calls,
                            # 对所有步骤(含非多模态)统一强制工具调用,防止LLM跳过工具直接返回结果
                            force_tool_choice = "required"
                            should_retry = True
                            break
                    # 工具调用幻觉防护门禁: 动作类步骤重试后仍无工具调用 → 拒绝幻觉结果
                    # 根因: LLM 在 json_object 模式下可能不产出 tool_calls,
                    # 直接在 content 返回 {"success": true, "attachments": [...]} 幻觉 JSON,
                    # 导致文件未实际创建却标记完成。此门禁拦截该场景,强制 FAILED。
                    # 认知类步骤(无动作类关键词)豁免,允许无工具调用完成。
                    # 纯总结呈现类步骤(is_pure_summary_step)豁免,允许基于已有数据返回结果。
                    # 远程调用类步骤豁免: 条件性收敛引导重试后仍无工具调用属正常收敛
                    # (92f6e9d6回归实证),与循环后门禁(下方)豁免语义保持一致。
                    if (
                        not step_tool_called
                        and step_requires_tool_call(step.description, step.step_type)
                        and not step_references_remote_tools_only(step.description)
                    ):
                        logger.warning(
                            f"Step [{step.id}] action step claimed completion without calling any tool, "
                            f"hallucinated result rejected (tool-call hallucination guard)"
                        )
                        step.status = ExecutionStatus.FAILED
                        step.success = False
                        step.error = build_missing_tool_error(
                            step.description,
                            plan.language if is_reply_language_enabled() else None,
                        )
                        yield self._make_step_event(
                            step, StepEventStatus.FAILED,
                            progress=last_progress,
                            message=pick_localized(
                                "步骤未调用工具即声明完成,已拒绝(防止工具调用幻觉)",
                                "The step claimed completion without calling any tool; "
                                "rejected (tool-call hallucination guard)",
                                language,
                            ),
                        )
                        yield ErrorEvent(error=step.error)
                        return
                    step.status = ExecutionStatus.COMPLETED
                    try:
                        parsed_obj = await self._json_parser.invoke(event.message)
                        new_step = Step.model_validate(parsed_obj)
                        step.success = new_step.success
                        step.result = new_step.result
                        step.attachments = new_step.attachments
                    except Exception as e:
                        logger.warning(f"Failed to parse step result JSON, using fallback result: {str(e)}")
                        # 降级时根据步骤级工具调用情况判断 success:
                        # - 有工具调用(step_tool_called=True): 执行已发生,允许降级成功
                        # - 无工具调用且非动作类步骤: 纯推理步骤,允许降级成功
                        # - 无工具调用且远程调用类步骤: 收敛豁免(92f6e9d6),允许降级成功
                        # - 无工具调用且动作类步骤: 已被上方门禁拦截,此处不会走到(防御性处理)
                        step.success = (
                            step_tool_called
                            or not step_requires_tool_call(step.description, step.step_type)
                            or step_references_remote_tools_only(step.description)
                        )
                        step.result = event.message[:2000] if event.message else pick_localized(
                            "任务执行完成（结果解析降级）",
                            "Task completed (result parsing degraded)",
                            language,
                        )
                    # 批量任务完整性校验门禁(复用no_tool_retry_done,每步最多一次重试)
                    # 修复: 原代码在step.result尚未设置时调用verify_batch_completeness,
                    #   导致count_completed_items始终返回0(attachments/result均为空),
                    #   无罪推定逻辑(completed==0 and step.result)因step.result为空而失效,
                    #   误报"目标N项完成0项",LLM被强制重试浪费多轮token(会话6a9c2c12根因)。
                    #   现移到step.result解析之后,确保校验时step.result和attachments已填充,
                    #   无罪推定可正确生效。
                    is_complete, guidance = verify_batch_completeness(step, language)
                    if not is_complete and not no_tool_retry_done:
                        logger.warning(f"Step [{step.id}] batch task completeness check failed: {guidance}")
                        no_tool_retry_done = True
                        query = ReActAgent._build_execution_query(
                            plan, step, message,
                            special_capability_keywords=self._agent_config.special_capability_keywords,
                        ) + "\n\n" + guidance + "\n\n" + pick_localized(
                            _FORCE_ROUND_NARRATION_ZH, _FORCE_ROUND_NARRATION_EN, language,
                        )
                        force_tool_choice = "required"
                        # 重试前重置步骤状态(上方已设置COMPLETED,需回退为RUNNING)
                        step.status = ExecutionStatus.RUNNING
                        should_retry = True
                        break
                    # 部分完成附警告(允许COMPLETED但标记,供前端/日志可观测)
                    if not is_complete and guidance:
                        step.result = f"⚠️ {guidance}\n\n{step.result}" if step.result else guidance
                    # 步骤完成时 progress=100,前端据此完成进度条
                    yield self._make_step_event(step, StepEventStatus.COMPLETED, progress=100)
                    if step.result:
                        # 步骤结果消息清洗: 步骤JSON解析降级时step.result为LLM原文,
                        # 可能残留交付JSON块, 剥离防止中间消息泄漏结构化数据
                        cleaned_result, _ = sanitize_delivery_json(step.result)
                        if self._is_promotable_final_answer(plan, step, cleaned_result):
                            # 末步结果即完整答案(无附件交付): 不输出中间气泡,
                            # 由汇总阶段原样作为最终消息交付一次,根治"同一内容输出两遍"
                            self._promoted_final_answer = cleaned_result
                            logger.info(
                                f"Step [{step.id}] is the final step and its result is a complete answer, "
                                f"skipping intermediate bubble and promoting to final message ({len(cleaned_result)} chars)"
                            )
                        else:
                            yield MessageEvent(role="assistant", message=cleaned_result)
                    continue
                elif isinstance(event, ErrorEvent):
                    step.status = ExecutionStatus.FAILED
                    step.error = event.error
                    step.retry_count += 1

                    if self._can_retry_step(step):
                        logger.warning(
                            f"Step [{step.id}] failed on attempt {step.retry_count}, auto-retrying: {event.error[:100]}"
                        )
                        # 失败重试时保持上次进度,前端可看到中断位置
                        yield self._make_step_event(
                            step, StepEventStatus.FAILED,
                            progress=last_progress,
                            message=pick_localized(
                                f"步骤失败(将重试{step.retry_count}/{_MAX_RETRY_COUNT}): "
                                f"{event.error[:100]}",
                                f"Step failed (retrying {step.retry_count}/{_MAX_RETRY_COUNT}): "
                                f"{event.error[:100]}",
                                language,
                            )
                        )
                        # 构建重试query(注入失败原因,引导LLM换策略)
                        query = ReActAgent._build_execution_query(
                            plan, step, message, failure_error=event.error,
                            special_capability_keywords=self._agent_config.special_capability_keywords,
                        )
                        step.status = ExecutionStatus.RUNNING
                        should_retry = True
                        break
                    # 不可重试或重试耗尽: 返回失败,交由Planner决策
                    yield self._make_step_event(step, StepEventStatus.FAILED)
                yield event

            if not should_retry:
                break

        # 4.循环迭代完成后，若步骤未被显式标记则降级为完成
        if step.status not in (ExecutionStatus.COMPLETED, ExecutionStatus.FAILED):
            # 工具调用幻觉防护: 动作类步骤迭代结束未调用工具 → 标记 FAILED
            # 覆盖 invoke 循环因 max_iterations 或异常退出但未产出 MessageEvent 的场景
            # 远程调用类步骤豁免: 前序步骤已获取数据时收敛作答合法(92f6e9d6回归)
            if (
                not step_tool_called
                and step_requires_tool_call(step.description, step.step_type)
                and not step_references_remote_tools_only(step.description)
            ):
                logger.warning(
                    f"Step [{step.id}] ended iteration without calling any tool; action step marked failed (tool-call hallucination guard)"
                )
                step.status = ExecutionStatus.FAILED
                step.success = False
                step.error = build_missing_tool_error(
                            step.description,
                            plan.language if is_reply_language_enabled() else None,
                        )
                yield self._make_step_event(
                    step, StepEventStatus.FAILED,
                    progress=last_progress,
                    message=pick_localized(
                        "步骤迭代结束未调用工具,标记失败(防止工具调用幻觉)",
                        "The step ended without calling any tool; marked failed "
                        "(tool-call hallucination guard)",
                        language,
                    ),
                )
                return
            step.status = ExecutionStatus.COMPLETED
            if not step.result:
                step.success = True
                step.result = pick_localized(
                    "任务执行完成（Agent迭代结束未生成结构化结果）",
                    "Task completed (the agent loop ended without a structured result)",
                    language,
                )

    @staticmethod
    def _make_step_event(
        step: Step,
        status: StepEventStatus,
        progress: int = 0,
        message: str = "",
    ) -> StepEvent:
        """创建步骤事件(深拷贝step快照,防止后续step状态变更污染已产出事件)

        根因修复(会话bffcb4ae): StepEvent.step 持有共享可变引用,
        react.py 中 step.status = COMPLETED 赋值会污染所有已产出但尚未持久化的事件,
        导致 DB 快照错误捕获 completed(38/72事件受影响)。
        深拷贝隔离后,事件中的 step 快照不再受后续状态变更影响。
        """
        return StepEvent(
            step=step.model_copy(deep=True),
            status=status,
            progress=progress,
            message=message,
        )

    # 晋升最小长度: 过短的结果多为过程汇报,交由汇总层生成完整最终回复
    _PROMOTE_MIN_CHARS = 80

    def _is_promotable_final_answer(self, plan: Plan, step: Step, result: str) -> bool:
        """末步结果是否可直接晋升为最终答案(防同一内容在消息流输出两遍)

        根因: 执行阶段把steps.result作为助手消息推送一次, 汇总阶段又生成
        一次最终回复, 单步/末步任务(如技能模板输出)因此重复展示同一内容。
        满足以下条件时跳过中间气泡, 由汇总阶段原样交付一次:
        - 本步骤为计划中最后一个未完成步骤(其余步骤均已结束)
        - 单步计划, 或末步为呈现类(presentation, 其result即对用户的答复)
        - 无附件交付(有文件的总结需要文件清单与交付说明)
        - 结果文本足够完整(过短视为过程汇报)
        """
        if not result or len(result.strip()) < self._PROMOTE_MIN_CHARS:
            return False
        if step.attachments:
            return False
        if not all(s.done for s in plan.steps):
            return False
        return len(plan.steps) == 1 or step.step_type == "presentation"

    def take_promoted_final_answer(self) -> Optional[str]:
        """取走晋升的最终答案(取后清空,避免跨轮次复用)"""
        answer = getattr(self, "_promoted_final_answer", None)
        self._promoted_final_answer = None
        return answer

    @staticmethod
    def _estimate_step_progress(tool_call_count: int) -> int:
        """基于工具调用计数估算步骤进度()

        估算策略:
        - 1次工具调用: 25% (初期快速推进,让用户感知到任务已启动)
        - 2次工具调用: 45%
        - 3次工具调用: 60%
        - 4次工具调用: 70%
        - 5次工具调用: 78%
        - 后续每次 +2%,上限 90% (保留 10% 余量给最终总结,避免接近100误导用户)

        算法不依赖 max_iterations(不同步骤迭代次数差异大),保证:
        - 少工具调用步骤(1-3次): 进度推进明显,用户体验好
        - 多工具调用步骤(5+次): 进度收敛,不会过早接近100

        Args:
            tool_call_count: 步骤内已完成的工具调用次数(>=1)

        Returns:
            进度百分比 0-100,永远不会返回100(100 由 COMPLETED 事件显式设置)
        """
        if tool_call_count <= 0:
            return 0
        # 渐进推进表: [N次工具调用] -> 进度百分比
        progress_table = [25, 45, 60, 70, 78]
        if tool_call_count <= len(progress_table):
            return progress_table[tool_call_count - 1]
        # 超过5次后,每次推进2%,上限90%
        extra = tool_call_count - len(progress_table)
        return min(90, 78 + extra * 2)

    @staticmethod
    def _can_retry_step(step: Step) -> bool:
        """判断失败步骤是否可以自动重试

        不可重试条件:
        1. 重试次数已达上限(_MAX_RETRY_COUNT)
        2. 错误信息包含不可重试标记(如迭代溢出,重试会导致无限循环)
        """
        if step.retry_count > _MAX_RETRY_COUNT:
            return False
        if step.error:
            for marker in _NON_RETRYABLE_ERROR_MARKERS:
                if marker in step.error:
                    return False
        return True

    @staticmethod
    def _build_execution_query(
            plan: Plan, step: Step, message: Message,
            failure_error: Optional[str] = None,
            special_capability_keywords: Optional[List[str]] = None,
    ) -> str:
        """构建执行query,可选注入失败原因用于重试引导

        注入前序步骤完成结果,防止LLM重复执行已完成的操作(如重复下载)。
        对专业领域能力步骤(天气/地图/位置/多模态等),主动注入MCP工具搜索引导,
        防止LLM首调即退化到search_web而跳过MCP工具(根因)。

        Args:
            plan: 当前计划
            step: 当前步骤
            message: 用户消息
            failure_error: 上次执行的失败原因(重试时注入,引导LLM尝试替代方案)
            special_capability_keywords: 专业能力关键词(外置),
                None时使用模块默认值;生产环境由调用方传入self._agent_config.special_capability_keywords
        """
        step_description = step.description
        language = plan.language if is_reply_language_enabled() else None

        # 注入前序步骤完成情况,让LLM知晓已完成的操作和产出的文件
        prior_context = ReActAgent._build_prior_steps_context(plan, step)
        if prior_context:
            label = pick_localized("当前步骤：", "Current step: ", language)
            step_description = f"{prior_context}\n\n{label}{step_description}"

        # 专业能力步骤: 主动注入MCP工具直接调用引导(预防性,首调即生效)
        # 根因: 专业能力查询步骤首调即用search_web,因search_web也是工具
        # 未触发no_tool_retry,导致MCP工具从未被调用。此处主动提示确保首调优先MCP。
        # MCP直接加载: 工具已全量加载到工具列表,按步骤关键词装配对应MCP工具schema
        # 外置: 关键词从AgentConfig注入,运维可通过config.yaml调整
        mcp_hint = ReActAgent._build_mcp_capability_hint(
            step.description, special_capability_keywords, language
        )
        if mcp_hint:
            step_description = f"{step_description}\n\n{mcp_hint}"

        # Batch39 / 方向4: 事前合并引导(量化目标感知)
        # 仅当步骤含量化目标 N(>=5)时注入,引导 LLM 合并批量同类操作为单次 shell_execute
        consolidation_hint = get_consolidation_guidance(step.description, language)
        if consolidation_hint:
            step_description = f"{step_description}{consolidation_hint}"

        if failure_error:
            # 重试场景: 在步骤描述中注入失败原因,引导LLM换策略
            truncated_error = failure_error[:200]
            retry_note = pick_localized(
                f"\n\n⚠️ 上次执行失败(第{step.retry_count}次),失败原因: {truncated_error}\n"
                f"请尝试替代方案。",
                f"\n\n⚠️ The previous run failed (attempt {step.retry_count}); reason: "
                f"{truncated_error}\nTry an alternative approach.",
                language,
            )
            step_description = f"{step_description}{retry_note}"
        # 多模态直发提示: 图片已以image_url块附在本轮消息中,引导LLM直接看图分析,
        # 避免仍绕道外部视觉MCP工具(该工具路径是非多模态LLM的降级方案);
        # 并声明图片生命周期契约(首轮注入→轮内驱逐→下步重注入),防止LLM在轮内
        # 图片被驱逐后不信任首轮视觉结论,绕道浏览器重看已附带图片
        # (生产73a51f42实锤: 自建HTML+HTTP服务重看,浪费10+次工具调用)
        attachments_text = "\n".join(message.attachments)
        image_list = list(getattr(message, "images", None) or [])
        if image_list:
            attached_names = ", ".join(img.name for img in image_list if img.name)
            image_hint = pick_localized(
                f"\n[图片已附带] 以下图片已直接附在本步骤首轮消息中({attached_names}): "
                f"可直接进行视觉理解/OCR/物体识别/位置推断/场景描述,无需调用外部视觉MCP工具; "
                f"仅读取图片元数据(EXIF/GPS/尺寸)时使用shell_execute+Pillow\n"
                f"图片生命周期(重要): 图片仅在本步骤首轮消息中可见,调用工具后的后续轮次不再可见;"
                f"首轮看图结论(物体/场景/文字/光照)是可靠直接证据,后续轮次凭记忆继续执行;"
                f"需复核画面细节时等下一步骤(图片会自动重新附带);"
                f"严禁用browser_navigate/browser_view/构建本地页面等方式重新查看已附带图片"
                f"(含其OSS URL,浏览器直开纯图片URL为空白页)",
                f"\n[Images attached] The following images are attached directly to the first "
                f"message of this step ({attached_names}): you can perform visual understanding / "
                f"OCR / object recognition / location inference / scene description directly; no "
                f"external vision MCP tool is needed. Use shell_execute + Pillow only to read image "
                f"metadata (EXIF/GPS/size).\nImage lifecycle (important): images are visible only in "
                f"the first message of this step and disappear in later rounds after tool calls; "
                f"conclusions from the first look (objects/scene/text/lighting) are reliable direct "
                f"evidence and can be carried forward from memory; if you need to re-check visual "
                f"details, wait for the next step (images are attached again automatically); never "
                f"re-open attached images via browser_navigate/browser_view or by building local "
                f"pages (including their OSS URL, which renders a blank page in a browser).",
                language,
            )
            attachments_text += image_hint
        query = get_prompt_pack(language).execution.format(
            message=message.message,
            attachments=attachments_text,
            language=language_display_name(plan.language),
            step=step_description,
        )
        return with_language_block(query, language)

    @staticmethod
    def _build_prior_steps_context(plan: Plan, current_step: Step) -> str:
        """构建前序步骤完成情况摘要(DRY重构,委托共享构建器)"""
        from app.domain.agents.context.step_context_builder import build_prior_steps_context
        return build_prior_steps_context(
            plan, current_step, context_type="execution",
            language=plan.language if is_reply_language_enabled() else None,
        )

    @staticmethod
    def _is_special_capability_step(
            step_description: str,
            keywords: Optional[List[str]] = None,
    ) -> bool:
        """判断步骤是否涉及专业领域能力(需优先使用MCP工具)

        涵盖两类通用能力类别(非特定供应商或业务场景,保持通用型智能体定位):
        1. 多模态能力: 图片/OCR/语音/视频/视觉等
        2. 专业领域服务: 天气/地图/位置/翻译/汇率等(通常由MCP工具提供)

        用于触发针对性的MCP工具直接调用引导,防止LLM在json_object模式下
        直接假设专业能力工具不可用而退化到search_web。

        内置工具/能力排除(与TOOL_SELECTION_GUIDE_ZH/BUILT_IN_CAPABILITY_ZH对齐):
        步骤已指定内置工具(deep_research/search_web)、内置编程能力库
        (pandas/openpyxl/python-docx等)或已知MCP工具名(含mcp_前缀)时,
        返回False,不注入MCP调用引导。避免"使用deep_research研究...多模态方向"
        这类步骤因"多模态"命中关键词而误注入MCP引导,与已指定的
        内置工具冲突导致LLM困惑空转。

        英文关键词大小写不敏感。召回优先于精确:误判的代价仅为"多提示一次MCP",
        漏判的代价是"LLM用search_web替代MCP专业工具"。

        关键词来源(外置):
        - keywords参数显式传入时使用该列表(生产环境由AgentConfig注入)
        - keywords为None时使用模块级_DEFAULT_SPECIAL_CAPABILITY_KEYWORDS默认值(兼容旧调用)

        Args:
            step_description: 步骤描述文本
            keywords: 专业能力关键词列表,None时使用默认值

        Returns:
            True表示步骤涉及专业领域能力,应优先使用MCP工具
        """
        special_keywords = keywords if keywords is not None else _DEFAULT_SPECIAL_CAPABILITY_KEYWORDS
        desc_lower = step_description.lower()
        # 步骤已指定内置工具/能力库/已知MCP工具名时,无需MCP调用引导
        # (避免与内置工具优先原则冲突,见_BUILT_IN_TOOL_MARKERS设计动机)
        if any(marker in desc_lower for marker in _BUILT_IN_TOOL_MARKERS):
            return False
        if _MCP_TOOL_NAME_PREFIX in desc_lower:
            return False
        return any(kw in desc_lower for kw in special_keywords)

    @staticmethod
    def _build_mcp_capability_hint(
            step_description: str,
            keywords: Optional[List[str]] = None,
            language: Optional[str] = None,
    ) -> Optional[str]:
        """构建专业能力MCP工具直接调用引导(步骤开始时主动注入,预防性)

        当步骤涉及专业领域能力时,主动注入MCP工具直接调用引导,
        防止LLM直接退化到search_web而跳过MCP工具。

        MCP直接加载模式: MCP工具已全量加载到工具列表(以mcp_前缀标识),
        按步骤关键词自动装配对应MCP工具schema,LLM可直接从工具列表中
        选择匹配的MCP工具调用,无需搜索/描述中间步骤。

        与_build_no_tool_retry_guidance的区别:
        - 本方法在步骤开始时主动注入(预防性,首调即生效)
        - _build_no_tool_retry_guidance在未调用工具重试时注入(纠正性,兜底)

        根因: 天气查询步骤ReAct首调即用search_web,
        未触发no_tool_retry(因为search_web也是工具),导致MCP工具从未被调用。
        本方法在步骤开始时主动提示,确保首调即优先使用MCP工具。

        Args:
            step_description: 当前步骤的描述文本
            keywords: 专业能力关键词列表,None时使用默认值(外置)

        Returns:
            MCP工具直接调用引导文本,非专业能力步骤返回None
        """
        if not ReActAgent._is_special_capability_step(step_description, keywords):
            return None
        return pick_localized(
            "【系统提示】本步骤涉及专业领域能力,"
            "**必须优先在工具列表中查找以`mcp_`前缀开头的工具直接调用**"
            "(如mcp_amap_weather查天气、视觉理解MCP工具做图片识别),"
            "工具schema已全量加载,直接传入参数调用即可。"
            "只有工具列表中无匹配的MCP工具时,才可改用search_web兜底。",
            "[System hint] This step involves a specialized capability. "
            "**You MUST first look for tools with the `mcp_` prefix in the tool list and call "
            "them directly** (e.g. mcp_amap_weather for weather, a vision MCP tool for image "
            "recognition). Tool schemas are fully loaded; just pass the arguments. Only when no "
            "matching MCP tool exists may you fall back to search_web.",
            language,
        )

    @staticmethod
    def _build_no_tool_retry_guidance(
            step_description: str,
            keywords: Optional[List[str]] = None,
            language: Optional[str] = None,
    ) -> str:
        """构建无工具调用重试引导提示

        分析步骤描述,生成针对性的工具调用引导。
        对涉及专业领域能力的步骤,额外提示优先使用MCP工具直接调用,
        防止LLM直接假设工具不可用而跳过工具调用。

        Args:
            step_description: 当前步骤的描述文本
            keywords: 专业能力关键词列表,None时使用默认值(外置)

        Returns:
            引导提示文本,追加到执行query末尾
        """
        guidance = pick_localized(
            "\n\n【系统提示】上一次执行未调用任何工具就直接返回了结果。"
            "步骤执行必须先通过工具调用获取信息或执行操作。"
            "禁止将设计思路/实现计划等叙述性文本当作步骤结果输出"
            "(如'Let me write...'/布局方案描述),此类输出会被反幻觉校验拒绝并导致步骤失败;"
            "若你正准备描述计划,请立即改为直接调用工具执行第一步。"
            "请使用合适的工具(如shell_execute/read_file/write_file/"
            "mcp_前缀MCP工具/search_web等)完成任务后,再输出最终结果。",
            "\n\n[System hint] The previous run returned a result without calling any tool. "
            "Step execution must obtain information or perform actions through tool calls first. "
            "Never output narrative text such as design ideas or implementation plans as the step "
            "result (e.g. 'Let me write...' or layout descriptions); such output is rejected by the "
            "anti-hallucination check and fails the step. If you are about to describe a plan, "
            "immediately switch to calling a tool for the first step instead. Use the appropriate "
            "tools (shell_execute / read_file / write_file / mcp_ tools / search_web, etc.) to "
            "finish the task, then output the final result.",
            language,
        )
        # 专业能力关键词检测,提示优先使用MCP工具直接调用
        if ReActAgent._is_special_capability_step(step_description, keywords):
            guidance += pick_localized(
                "\n特别注意:本步骤涉及专业领域能力,"
                "**必须优先在工具列表中查找以`mcp_`前缀开头的工具直接调用**"
                "(如mcp_amap_weather/视觉理解MCP工具等),"
                "而非直接假设工具不可用或退化到search_web。",
                "\nSpecial note: this step involves a specialized capability. **You MUST first "
                "look for tools with the `mcp_` prefix in the tool list and call them directly** "
                "(e.g. mcp_amap_weather / a vision MCP tool); do not assume they are unavailable "
                "or fall back to search_web.",
                language,
            )
        # 强制轮关闭思考(启用required)后无思考流,首个调用先行简报恢复可见叙述
        guidance += "\n\n" + pick_localized(
            _FORCE_ROUND_NARRATION_ZH, _FORCE_ROUND_NARRATION_EN, language,
        )
        return guidance

    @staticmethod
    def _build_remote_convergence_guidance(language: Optional[str] = None) -> str:
        """构建远程调用类步骤条件性收敛引导提示

        专用于远程调用类步骤(mcp_/skill_/a2a_,见step_references_remote_tools_only)
        未调用工具时的重试引导。与_build_no_tool_retry_guidance的区别:
        - 本方法采用条件式语义: 数据已齐→允许直接呈现;数据不足→仍需调用远程工具
        - 不强制tool_choice=required,避免迫使LLM重复轮询同一远程工具
          (生产92f6e9d6回归实证: 下载任务已完成后仍重复执行下载MCP)

        Args:
            language: 工作语言(引导文案按此渲染;None=中文)

        Returns:
            条件性收敛引导文本,追加到执行query末尾
        """
        return pick_localized(
            "\n\n【系统提示】上一次执行未调用工具。本步骤为远程调用类步骤(MCP/Skill/A2A)。"
            "若前序步骤的执行结果已包含完成本步骤所需的全部数据"
            "(如任务状态、结果清单、下载地址等),可直接基于已有数据整理输出结果,"
            "无需重复调用远程工具;"
            "仅当前序数据不足以完成本步骤时,才必须调用步骤指定的远程工具实际执行。",
            "\n\n[System hint] The previous run did not call any tool. This step is a remote-call "
            "step (MCP/Skill/A2A). If previous step results already contain all data needed for "
            "this step (task status, result list, download URL, etc.), organize and output the "
            "result directly from that data without calling the remote tool again; only when the "
            "existing data is insufficient must you call the remote tool specified by the step.",
            language,
        )

    async def _invoke_summarize_llm(
        self,
        query: str,
        progress_notifier: Optional[Callable[[str], Awaitable[None]]] = None,
        language: Optional[str] = None,
    ) -> Dict[str, Any]:
        """summarize专用LLM调用(有界等待+周期心跳,会话9843490e实锤防御)

        与执行轮次调用的差异:
        - wait_for总上界(_SUMMARIZE_LLM_TIMEOUT_SECONDS)严格小于任务无事件
          看门狗超时(300s): 非流式调用挂死时读超时与看门狗相等会竞态误杀,
          此处超时抛asyncio.TimeoutError由summarize转ErrorEvent走兜底交付;
        - 周期心跳: 等待期间经progress_notifier发布进度事件(契约同ShellTool),
          重置看门狗计时器, 覆盖前置阶段耗时较长导致的裕量不足。

        Args:
            query: 汇总提示词
            progress_notifier: 周期进度发布器(可选)
            language: 工作语言(心跳文案按此渲染;None=中文)
        """
        heartbeat_task: Optional[asyncio.Task] = None
        if progress_notifier is not None:
            heartbeat_text = status_text("summarize_heartbeat", language)

            async def _heartbeat_loop() -> None:
                # 先等待再发布: 正常快速返回(秒级)的调用不产生冗余心跳事件
                while True:
                    await asyncio.sleep(_SUMMARIZE_HEARTBEAT_SECONDS)
                    try:
                        await progress_notifier(heartbeat_text)
                    except Exception as e:
                        # 心跳失败(Redis不可达等)不阻断汇总主流程
                        logger.warning(f"Failed to publish summarize progress heartbeat (does not affect summary): {e}")

            heartbeat_task = asyncio.create_task(_heartbeat_loop())

        try:
            return await asyncio.wait_for(
                self._invoke_llm(
                    [{"role": "user", "content": query}],
                    format=None,
                    tools_enabled=False,
                ),
                timeout=_SUMMARIZE_LLM_TIMEOUT_SECONDS,
            )
        finally:
            if heartbeat_task is not None:
                heartbeat_task.cancel()

    async def summarize(
        self,
        known_files: list[str] | None = None,
        progress_notifier: Optional[Callable[[str], Awaitable[None]]] = None,
        language: Optional[str] = None,
    ) -> AsyncGenerator[BaseEvent, None]:
        """非流式汇总历史消息并生成最终回复（JSON解析）

        SUMMARIZE_PROMPT要求LLM返回JSON {message, attachments},
        解析后构造最终MessageEvent(is_final=True)交付。
        JSON解析失败时降级为原始文本+已知文件列表。

        Args:
            known_files: 已知需要交付给用户的文件路径列表
            progress_notifier: 长等待进度发布器(可选,契约同ShellTool):
                调用期间周期发布心跳事件重置任务无事件看门狗计时器,
                防止慢速/挂死LLM调用被300s硬超时误杀(会话9843490e实锤)。
        """
        files_text = pick_localized("（无）", "(none)", language)
        if known_files:
            files_text = "\n".join(f"  - {fp}" for fp in known_files)

        # 末步结果晋升: 执行阶段已抑制该结果的中间气泡(防同一内容输出两遍),
        # 此处原样作为最终消息交付一次; 有交付文件时仍走汇总LLM以生成文件交付说明
        promoted = self.take_promoted_final_answer()
        if promoted and not known_files:
            promoted_text, _ = sanitize_delivery_json(promoted)
            promoted_text = await self._guard_final_text(promoted_text, language)
            logger.info(
                f"Summary reuses last-step result as final answer ({len(promoted_text)} chars), skipping summarize LLM call"
            )
            async for evt in self._stream_final_answer(promoted_text):
                yield evt
            return

        # 按本次工作语言选择提示词包：总结是最容易沿用上下文语言的环节
        query = self._build_summarize_query(files_text, language)

        try:
            message = await self._invoke_summarize_llm(query, progress_notifier, language)
        except asyncio.TimeoutError:
            logger.error(
                f"Summarize LLM call timed out (>{_SUMMARIZE_LLM_TIMEOUT_SECONDS}s), "
                f"falling back to step-result delivery"
            )
            yield ErrorEvent(
                error=pick_localized(
                    f"AI模型汇总超时(>{_SUMMARIZE_LLM_TIMEOUT_SECONDS}秒),已启用步骤结果兜底交付",
                    f"The AI summary timed out (>{_SUMMARIZE_LLM_TIMEOUT_SECONDS}s); delivering from "
                    f"step results as a fallback.",
                    language,
                )
            )
            return
        except Exception as e:
            logger.error(f"Summarize LLM call failed: {str(e)}")
            yield ErrorEvent(error=pick_localized(
                f"AI模型汇总失败，请重试: {str(e)[:100]}",
                f"The AI summary failed; please retry: {str(e)[:100]}",
                language,
            ))
            return

        if not message or not message.get("content"):
            yield ErrorEvent(error=pick_localized(
                "Agent未能生成有效汇总内容",
                "The agent could not generate a valid summary.",
                language,
            ))
            return

        raw_content = message["content"]
        try:
            parsed_obj = await self._json_parser.invoke(raw_content)
            parsed_message = Message.model_validate(parsed_obj)
            final_message = parsed_message.message or pick_localized(
                "任务已完成。", "The task is complete.", language,
            )
            llm_attachments = parsed_message.attachments or []
        except Exception as e:
            # 整体JSON解析失败: LLM可能输出"执行轨迹正文+末尾JSON"混合体
            # (会话10ea58f0), 先从混合文本恢复末尾{message,attachments}载荷,
            # 避免降级为含执行轨迹与交付JSON泄漏块的raw_content全文
            recovered_message, recovered_attachments = recover_message_payload(raw_content)
            if recovered_message:
                logger.info("Overall summary JSON parsing failed, recovered trailing message payload from mixed text")
                final_message = recovered_message
                llm_attachments = recovered_attachments
            else:
                logger.warning(f"Summary JSON parsing failed, falling back to raw text: {str(e)}")
                final_message = raw_content or pick_localized(
                    "任务已完成，但无法生成结构化总结。",
                    "The task is complete, but no structured summary could be generated.",
                    language,
                )
                llm_attachments = []

        # 交付验收(防线单一入口,会话21503702/9843490e/24008e50/69f627ac防线收敛):
        # 对解析成功/载荷恢复/纯文本降级全路径统一"清洗+判定"——heredoc命令段
        # 剥离后残留为空(纯命令段)或命中确定性判废判据(短命令/命令污染/超长
        # 内联脚本)即走ErrorEvent→flow层步骤结果兜底;概率性漂移倾向仅作观测
        # 信号上报指标(不拦截),新形态先可观测再依数据升级为拦截。
        final_message, verdict = evaluate_final_message(final_message)
        if not verdict.accepted:
            # 判废文案原因感知: 命令类→命令漂移;失控重复→重复异常;其余→内容为空
            command_reasons = ("shell_command", "command_blob", "inline_script")
            detail = pick_localized(
                "疑似命令文本漂移" if verdict.reason in command_reasons
                or (verdict.reason == "empty" and verdict.command_stripped)
                else ("内容重复异常" if verdict.reason == "repetition" else "内容为空"),
                "suspected shell-command drift" if verdict.reason in command_reasons
                or (verdict.reason == "empty" and verdict.command_stripped)
                else ("duplicate content" if verdict.reason == "repetition" else "empty content"),
                language,
            )
            logger.warning(
                f"Final summary text rejected (reason={verdict.reason}), falling back to step-result delivery: {final_message[:120]}"
            )
            yield ErrorEvent(error=pick_localized(
                f"汇总内容异常({detail}),已启用步骤结果兜底交付",
                f"The summary content was rejected ({detail}); delivering from step results as a fallback.",
                language,
            ))
            return

        # 交付JSON泄漏清洗(会话24008e50): LLM可能把工具交付schema
        # {"success","result","attachments"}复述进正文(上下文模仿漂移),
        # 剥离泄漏块并将其中attachments提升为正式附件
        final_message, leaked_attachments = sanitize_delivery_json(final_message)
        final_message = await self._guard_final_text(final_message, language)

        # 附件合并策略(会话21503702实锤修复): LLM显式声明(含泄漏提升)非空时
        # 以声明为准,严禁与known_files无条件合并——known_files是全量同步文件,
        # LLM正确声明"唯一交付物"仍被稀释成6附件(4上传原件+2版本交付物)。
        # 空声明时才以known_files兜底(与flow层空附件自动填充语义对齐)。
        declared_files = list(dict.fromkeys(llm_attachments + leaked_attachments))
        all_files = declared_files if declared_files else list(known_files or [])
        attachments = [File(filepath=fp) for fp in all_files]

        # 汇总最终答案走流式切片,统一前后端交互契约
        # 附件随最终片(is_final=True)交付,增量片段(is_streaming=True)不携带附件
        async for evt in self._stream_final_answer(final_message, attachments=attachments):
            yield evt