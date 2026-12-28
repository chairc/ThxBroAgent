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

按步骤循环执行思考、工具调用与观察，并在失败时按策略重试或降级；
执行 query、步骤事件处理与汇总交付由同目录 Mixin 承载。
"""
import asyncio
import logging
from typing import AsyncGenerator, Optional

from app.core.features import is_reply_language_enabled
from app.domain.agents.language import reset_active_language, set_active_language
from app.domain.agents.prompts.zh.react import REACT_SYSTEM_PROMPT
from app.domain.agents.prompts.registry.packs import PromptPack, get_prompt_pack
from app.domain.agents.orchestration.react_agent_constants import (
    _MCP_TOOL_NAME_PREFIX,
    _RESEARCH_KEYWORDS,
)
from app.domain.agents.orchestration.react_agent_events import (
    _MAX_ASK_OPTIONS,  # noqa: F401 兼容既有再导出
    _build_ask_message,  # noqa: F401 兼容既有再导出
    _normalize_ask_options,  # noqa: F401 兼容既有再导出
)
from app.domain.agents.orchestration.react_agent_query import ReActQueryMixin
from app.domain.agents.orchestration.react_agent_step import ReActStepMixin, _StepRuntime
from app.domain.agents.orchestration.react_agent_summary import ReActSummaryMixin
from app.domain.agents.delivery.batch_verifier import get_consolidation_guidance
from app.domain.agents.core.agent_base import BaseAgent
from app.domain.agents.prompts.zh.system import SYSTEM_PROMPT
from app.domain.sessions.models.event import (
    BaseEvent,
    ErrorEvent,
    MessageEvent,
    StepEventStatus,
    ToolEvent,
)
from app.domain.sessions.models.message import Message
from app.domain.sessions.models.plan import ExecutionStatus, Plan, Step

logger = logging.getLogger(__name__)


class ReActAgent(
    ReActQueryMixin,
    ReActSummaryMixin,
    ReActStepMixin,
    BaseAgent,
):
    """基于ReAct架构的执行Agent"""

    name: str = "react"

    _system_prompt: str = SYSTEM_PROMPT + REACT_SYSTEM_PROMPT

    _prompt_language: Optional[str] = None

    _skills_prompt: str = ""

    _format: str = "json_object"  # format控制的是content、工具调用控制的是tool_calls两者不冲突

    _PROMOTE_MIN_CHARS = 80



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
        query = self._build_initial_step_query(plan, step, message, language)
        # 多模态直发: 用户图片附件以data URL随每步执行注入user消息
        # (BaseAgent.invoke内按_llm_supports_images守卫,非多模态LLM自动降级纯文本)
        runtime = _StepRuntime(
            plan=plan,
            step=step,
            message=message,
            language=language,
            query=query,
            image_urls=[img.data_url for img in message.images if img.data_url],
        )

        # 2.更新步骤的执行状态为运行中并返回Step事件
        step.status = ExecutionStatus.RUNNING
        yield self._make_step_event(step, StepEventStatus.STARTED, progress=0)

        # 3.执行(含自动重试循环)
        while True:
            should_retry = False
            tool_called = False  # 跟踪本次执行是否调用了任何工具
            # format与tool_choice协同: 强制工具调用时覆盖format为text,
            # 解除json_object内容约束(该约束与tool_choice=required冲突,
            # 导致LLM倾向返回JSON content而非tool_calls,会话c4f138b6暴露)。
            # 非强制时format=None回退到Agent默认(json_object),保持步骤结果JSON解析。
            retry_format = "text" if runtime.force_tool_choice else None
            async for event in self.invoke(
                    runtime.query, format=retry_format,
                    tool_choice=runtime.force_tool_choice, images=runtime.image_urls,
            ):
                if isinstance(event, ToolEvent):
                    tool_called = True
                    runtime.step_tool_called = True  # 步骤级累计(跨重试),用于幻觉防护门禁
                    events, action = self._handle_tool_event(runtime, event)
                    if action == "return_with_event":
                        # 挂起/登录失效: 先透传工具事件,再产出步骤/消息/等待事件
                        yield event
                    for ev in events:
                        yield ev
                    if action in ("return_with_event", "return_no_event"):
                        return
                    if action == "pass":
                        # 其他ToolEvent fall through到yield event,供前端展示工具调用详情
                        yield event
                    continue
                if isinstance(event, MessageEvent) and not getattr(event, "is_thinking", False):
                    # 改进A: is_thinking 守卫 — 思考事件透传到末尾 yield event,不被解析为 Step JSON
                    events, action = await self._handle_final_message_event(runtime, event, tool_called)
                    for ev in events:
                        yield ev
                    if action == "return":
                        return
                    if action == "retry":
                        should_retry = True
                        break
                    continue
                if isinstance(event, ErrorEvent):
                    events, action = self._handle_error_event(runtime, event)
                    for ev in events:
                        yield ev
                    if action == "retry":
                        should_retry = True
                        break
                    yield event
                    continue
                yield event

            if not should_retry:
                break

        # 4.循环迭代完成后，若步骤未被显式标记则降级为完成
        async for evt in self._finalize_unsettled_step(runtime):
            yield evt
