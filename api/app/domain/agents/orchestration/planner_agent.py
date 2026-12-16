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

"""规划 Agent。

把用户目标拆解为可执行步骤，并在执行过程中按策略更新计划。
"""
import logging
import re
from typing import Any, Optional, AsyncGenerator, Dict, List, Tuple

from app.domain.sessions.models.event import BaseEvent, MessageEvent, PlanEvent, PlanEventStatus
from app.domain.sessions.models.message import Message
from app.domain.sessions.models.plan import Plan, Step, ExecutionStatus
from app.domain.agents.delivery.deliverable_verifier import normalize_acceptance_criteria
from app.core.features import is_reply_language_enabled
from app.domain.agents.language import (
    is_injected_user_text,
    pick_localized,
    resolve_working_language,
    with_language_block,
)
from app.domain.agents.prompts.registry.packs import PromptPack, get_prompt_pack
from app.domain.agents.prompts.zh.planner import PLANNER_SYSTEM_PROMPT
from app.domain.agents.prompts.zh.system import SYSTEM_PROMPT_CORE
from app.domain.agents.core.agent_base import BaseAgent

"""
多Agent系统/flow=PlannerAgent+ReActAgent

顺序:
1. PlannerAgent生成规划;
2. 循环取出规划中的子步骤，让ReActAgent执行，依次迭代;
3. ReActAgent执行完每一个子步骤之后，需要将子步骤结果+Plan传递给PlannerAgent让其更新计划/Plan；
4. 循环取出规划中的子步骤，让ReActAgent执行，依次迭代;
5. ...
6. 直到所有子任务/步骤都完成，这时候将子步骤的所有结果汇总进行总结(ReActAgent);

PlannerAgent:
- 功能: 将用户的需求拆解成多个子任务+根据已完成的子任务更新规划
- 提示词: 创建规划的prompt、更新规划的prompt

ReActAgent:
- 功能: 迭代执行完每一个子任务、汇总所有的子任务进行总结
- 提示词: 执行任务的prompt、汇总总结prompt
"""

logger = logging.getLogger(__name__)


class PlannerAgent(BaseAgent):
    """规划Agent，用于将用户的任务/需求拆解成多个子步骤"""
    name: str = "planner"
    # 仅加载核心片段(身份+能力+MCP规则+交付规则+重要提示),不加载执行场景片段
    # (文件/搜索/浏览器/Shell/编码/写作规则+沙箱环境),节省约1500 token/次规划调用
    _system_prompt: str = SYSTEM_PROMPT_CORE + PLANNER_SYSTEM_PROMPT
    _format: Optional[str] = "json_object"
    _tool_choice: Optional[str] = "none"
    # 当前系统提示词使用的语言包，避免每轮重复拼接大段提示词
    _prompt_language: Optional[str] = None
    # 技能索引提示词（构造期与切换语言包时统一追加，避免包切换丢弃技能索引）
    _skills_prompt: str = ""
    # 计划解析失败时的兜底文案，按工作语言取用
    _FALLBACK_PLAN_TEXT: Dict[str, str] = {
        "zh": "我将为您处理这个任务。",
        "en": "I'll take care of this task for you.",
    }
    _FALLBACK_PLAN_TITLE: Dict[str, str] = {"zh": "任务处理", "en": "Task"}

    def _build_system_prompt(self) -> str:
        """会话构建时渲染提示词(平台名称可由后台DB覆盖, 无需重启进程)"""
        from app.domain.agents.prompts.zh.system import render_system_prompt_core
        return render_system_prompt_core() + PLANNER_SYSTEM_PROMPT

    def _get_available_tools(self) -> List[Dict[str, Any]]:
        """规划器不装配可调用工具(物理隔离,规划与执行职责分离)

        设计契约 _tool_choice="none" 在思考模式下失效: deepseek思考模式不支持
        tool_choice约束,API侧自动降级为自主决策(生产8ac99cab实锤: 规划器
        连续执行6次shell探索,40s+无计划产出,用户视角"LLM未输出就调用工具")。
        工具schema一旦挂载即存在被执行调用的风险,故此处分流:
        - 规划所需的工具信息通过 _build_tools_summary 文本摘要注入系统提示
        - 本方法返回空列表,使LLM物理上无法发起工具调用
        """
        return []

    # 批次 29: deep_research 纳入基础设施类别(最高优先级),
    # 原代码将其归入"其他工具"导致在工具摘要中被截断或位于底部,LLM 注意力权重低。
    _INFRA_TOOL_NAMES = frozenset({"shell", "browser", "file", "search", "message", "deep_research"})
    _MCP_SOURCE_PATTERN = re.compile(r"\[来源:\s*(.+?)\]")
    _CATEGORY_PRIORITY: Tuple[str, ...] = (
        "基础设施", "MCP专业工具", "技能", "A2A远程Agent", "其他工具",
        "Infrastructure", "MCP tools", "Skills", "A2A remote agents", "Other tools",
    )
    _MAX_DESC_LENGTH = 100
    _MAX_TOOLS_PER_CATEGORY = 15
    _MAX_SUMMARY_LENGTH = 4000

    def _build_tools_summary(self, language: Optional[str] = None) -> str:
        """构建可用工具摘要，按类别分组并限制总长度，供规划时参考

        策略：按类别分组 → 按优先级排序 → 逐类别填充至长度上限
        优势：结构化呈现帮助LLM快速定位工具；智能截断保证重要类别优先保留

        Args:
            language: 工作语言；``None`` 使用中文 schema 与兜底文案
        """
        categories = self._group_tools_by_category(language)
        if not categories:
            logger.debug("Tool summary: no tools available")
            return pick_localized("无可用工具", "No tools available", language)

        sections = self._build_category_sections(categories, language)
        summary = self._assemble_summary_with_limit(sections)

        total_tools = sum(len(v) for v in categories.values())
        logger.debug(f"Tool summary: {total_tools} tools, {len(categories)} categories, summary length {len(summary)}")

        return summary if summary else pick_localized(
            "无可用工具", "No tools available", language,
        )

    def _group_tools_by_category(self, language: Optional[str] = None) -> Dict[str, List[str]]:
        """遍历所有工具包，按类别分组并格式化条目

        Args:
            language: 工作语言；透传给工具包选择中英 schema
        """
        categories: Dict[str, List[str]] = {}
        for tool_pkg in self._tools:
            pkg_name = tool_pkg.name
            try:
                tools_list = tool_pkg.get_tools(language)
            except Exception as e:
                logger.warning(f"Failed to get tool list for package [{pkg_name}]: {e}")
                continue

            for t in tools_list:
                func = t.get("function", {})
                name = func.get("name", "")
                if not name:
                    continue
                desc = func.get("description", "")
                category = self._classify_tool(pkg_name, name, desc, language)
                entry = self._format_tool_entry(name, desc)
                categories.setdefault(category, []).append(entry)
        return categories

    @classmethod
    def _format_tool_entry(cls, name: str, desc: str) -> str:
        """格式化单个工具条目：取描述首行，移除冗余来源标签，超长截断"""
        first_line = desc.split("\n")[0].strip() if desc else name
        first_line = cls._MCP_SOURCE_PATTERN.sub("", first_line).strip()
        if not first_line:
            first_line = name
        if len(first_line) > cls._MAX_DESC_LENGTH:
            first_line = first_line[:cls._MAX_DESC_LENGTH - 3] + "..."
        return f"  - {name}: {first_line}"

    @classmethod
    def _classify_tool(
            cls, pkg_name: str, tool_name: str, description: str = "",
            language: Optional[str] = None,
    ) -> str:
        """根据工具包名、工具名和描述将工具归入语义类别

        Args:
            pkg_name: 工具包名
            tool_name: 工具名
            description: 工具描述
            language: 工作语言；``None`` 返回中文类别名
        """
        if pkg_name in cls._INFRA_TOOL_NAMES:
            return pick_localized("基础设施", "Infrastructure", language)
        if pkg_name == "mcp":
            server_name = cls._extract_mcp_server(description, tool_name)
            if not server_name:
                return pick_localized("MCP专业工具", "MCP tools", language)
            return pick_localized(
                f"MCP专业工具({server_name})", f"MCP tools({server_name})", language,
            )
        if pkg_name == "skill":
            return pick_localized("技能", "Skills", language)
        if pkg_name == "a2a":
            return pick_localized("A2A远程Agent", "A2A remote agents", language)
        return pick_localized("其他工具", "Other tools", language)

    @classmethod
    def _extract_mcp_server(cls, description: str, tool_name: str) -> str:
        """从描述的[来源:xxx]标签提取MCP服务名，兜底从工具名解析"""
        match = cls._MCP_SOURCE_PATTERN.search(description)
        if match:
            return match.group(1).strip()
        if tool_name.startswith("mcp_"):
            parts = tool_name.split("_")
            if len(parts) >= 2:
                return parts[1]
        return ""

    def _build_category_sections(
            self, categories: Dict[str, List[str]], language: Optional[str] = None,
    ) -> List[Tuple[str, str]]:
        """将分类字典构建为(类别前缀, 段落文本)列表，每类别限制条目数

        Args:
            categories: 分类字典
            language: 工作语言；``None`` 使用中文兜底文案
        """
        sections: List[Tuple[str, str]] = []
        for category, items in categories.items():
            total = len(items)
            if total > self._MAX_TOOLS_PER_CATEGORY:
                items = items[:self._MAX_TOOLS_PER_CATEGORY]
                items.append(pick_localized(
                    f"  - ...等共{total}个工具",
                    f"  - ... {total} tools in total",
                    language,
                ))
            header = f"{category}({total}):"
            sections.append((category, f"{header}\n" + "\n".join(items)))
        return sections

    def _category_sort_key(self, category: str) -> int:
        """计算分类排序键：匹配优先级前缀越靠前排序值越小"""
        for i, prefix in enumerate(self._CATEGORY_PRIORITY):
            if category.startswith(prefix):
                return i
        return len(self._CATEGORY_PRIORITY)

    def _assemble_summary_with_limit(self, sections: List[Tuple[str, str]]) -> str:
        """按类别优先级组装摘要，智能截断：逐类别填充，超限时在类别边界截断"""
        sorted_sections = sorted(sections, key=lambda s: self._category_sort_key(s[0]))

        result_parts: List[str] = []
        remaining = self._MAX_SUMMARY_LENGTH

        for category, section_text in sorted_sections:
            if remaining <= 0:
                logger.debug(f"Tool summary reached limit, skipping category: {category}")
                break

            separator_len = 2 if result_parts else 0
            needed = separator_len + len(section_text)

            if needed <= remaining:
                result_parts.append(section_text)
                remaining -= needed
            else:
                available = remaining - separator_len
                if available > 20:
                    result_parts.append(section_text[:available - 3] + "...")
                else:
                    logger.debug(f"Insufficient tool summary space, skipping category: {category}")
                remaining = 0

        return "\n\n".join(result_parts)

    async def _recent_user_texts(self, limit: int = 10) -> List[str]:
        """取最近若干条真实用户消息，用于无语言信号时的语言继承

        读取会话事件而非 Planner 自身记忆：对话内容记录在 ReAct 侧，
        Planner 记忆为空，直接读记忆会导致「继续」等续接消息丢失语言上下文。

        Args:
            limit: 最多回溯的条数

        Returns:
            历史用户消息文本（时间正序）
        """
        if not self._session_id:
            return []
        async with self._uow_factory() as uow:
            events = await uow.session.get_recent_dialog_messages(self._session_id, limit=40)
        texts: List[str] = []
        for event in events:
            if event.get("role") != "user":
                continue
            text = event.get("message")
            if not isinstance(text, str) or not text.strip():
                continue
            # 运行时注入的任务指令不是用户表态，不能作为语言偏好来源
            if is_injected_user_text(text):
                continue
            texts.append(text)
        return texts[-limit:]

    async def _resolve_work_language(self, text: str) -> Optional[str]:
        """解析本次工作语言

        Args:
            text: 本次用户消息

        Returns:
            工作语言；开关关闭时返回 ``None``（保持中文提示词与现状一致）
        """
        if not is_reply_language_enabled():
            return None
        try:
            history = await self._recent_user_texts()
        except Exception as exc:
            logger.debug(f"PlannerAgent failed to load history, determining language from current message only: {exc}")
            history = []
        return resolve_working_language(text, history)

    def _apply_prompt_pack(self, language: Optional[str]) -> PromptPack:
        """按工作语言切换系统提示词并返回对应提示词包

        Args:
            language: 工作语言；``None`` 表示开关关闭，固定中文包

        Returns:
            本次调用使用的提示词包
        """
        if language is None:
            # 开关关闭：不重建系统提示词，保持改造前的导入期快照逐字一致
            return get_prompt_pack("zh")
        desired = language
        pack = get_prompt_pack(desired)
        if self._prompt_language != desired:
            self._system_prompt = pack.system_core() + pack.planner_system
            if self._skills_prompt:
                self._system_prompt += "\n\n" + self._skills_prompt
            self._prompt_language = desired
        return pack

    async def create_plan(
            self,
            message: Message,
    ) -> AsyncGenerator[BaseEvent, None]:
        """根据用户传递的消息创建计划/规划，迭代返回对应的事件

        Args:
            message: 消息内容
        """
        language = await self._resolve_work_language(message.message)
        tools_summary = self._build_tools_summary(language)
        pack = self._apply_prompt_pack(language)

        query = pack.create_plan.format(
            message=with_language_block(message.message, language),
            attachments="\n".join(message.attachments),
            tools_summary=tools_summary,
            context_block="",
        )

        async for event in self.invoke(query):
            if isinstance(event, MessageEvent) and not getattr(event, "is_thinking", False):
                # 改进A: is_thinking 守卫 — 思考事件落入 else 透传,不被解析为 Plan JSON
                logger.info(f"PlannerAgent generated message: {event.message}")
                try:
                    parsed_obj = await self._json_parser.invoke(event.message)
                    plan = Plan.model_validate(parsed_obj)
                    # 工作语言由系统判定，模型回填值不可信：开启态一律覆盖
                    if language:
                        plan.language = language
                    # 判据格式在计划期收敛: 不可解析判据就地剔除(降级为不校验),
                    # 不留到交付期静默跳过(剔除条数计入AGENT_DELIVERY_GUARD)
                    normalize_acceptance_criteria(plan)
                except Exception as e:
                    logger.warning(f"Plan JSON parsing failed, creating fallback plan: {str(e)}")
                    # 会话取证(d141/cfae): 降级标题"任务处理"会原样流入会话列表,体验差;
                    # 改用用户消息截断兜底,同时计数器暴露降级率(Grafana观测规划质量)
                    try:
                        from app.core.metrics import AGENT_PLAN_DEGRADED
                        AGENT_PLAN_DEGRADED.inc()
                    except Exception:
                        pass  # 指标异常不阻断降级路径
                    plan = Plan(
                        title=(message.message or "").strip()[:30]
                        or self._FALLBACK_PLAN_TITLE.get(language or "zh", "Task"),
                        goal=message.message[:200],
                        language=language or "zh",
                        steps=[Step(id="1", description=message.message[:500])],
                        message=self._FALLBACK_PLAN_TEXT.get(
                            language or "zh", self._FALLBACK_PLAN_TEXT["en"]
                        ),
                    )

                yield PlanEvent(plan=plan, status=PlanEventStatus.CREATED)
            else:
                yield event

    async def update_plan(self, plan: Plan, step: Step) -> AsyncGenerator[BaseEvent, None]:
        """根据传递的原始规划+子步骤更新事件

        优化点：当计划发生实质性修改时，先发射 MessageEvent 向用户说明修订原因，
        再发射 PlanEvent(UPDATED)，消除静默更新，提升计划修订的透明度。

        当步骤FAILED时,追加恢复决策指令,引导LLM选择重试/跳过/终止策略。

        批次 27: 注入前序已完成步骤上下文(prior_steps_context),防止 LLM 重建已完成步骤。

        Args:
            plan: 计划
            step: 步骤
        """
        prior_steps_context = self._build_prior_steps_context(plan, step.id)
        language = plan.language if is_reply_language_enabled() else None
        pack = self._apply_prompt_pack(language)
        query = pack.update_plan.format(
            plan=plan.model_dump_json(),
            step=step.model_dump_json(),
            prior_steps_context=prior_steps_context,
        )
        query = with_language_block(query, language)

        # 失败步骤追加恢复决策指令,引导LLM选择重试/跳过/终止
        if step.status == ExecutionStatus.FAILED:
            query += self._build_recovery_directive(step)

        async for event in self.invoke(query):
            if isinstance(event, MessageEvent) and not getattr(event, "is_thinking", False):
                # 改进A: is_thinking 守卫 — 思考事件落入 else 透传,不被解析为 Plan JSON
                logger.info(f"PlannerAgent generated message: {event.message}")
                try:
                    parsed_obj = await self._json_parser.invoke(event.message)
                    updated_plan = Plan.model_validate(parsed_obj)
                    if language:
                        updated_plan.language = language
                    # 同create_plan: 更新计划时同样收敛判据格式,防止非法判据回流
                    normalize_acceptance_criteria(updated_plan)
                except Exception as e:
                    logger.warning(f"Plan update JSON parsing failed, keeping original plan: {str(e)}")
                    yield PlanEvent(plan=plan, status=PlanEventStatus.UPDATED)
                    continue

                new_steps = [Step.model_validate(s) for s in updated_plan.steps]

                first_pending_index = None
                for idx, s in enumerate(plan.steps):
                    if not s.done:
                        first_pending_index = idx
                        break

                if first_pending_index is not None:
                    # 捕获原始未完成步骤，用于变更检测（在修改plan.steps之前）
                    original_remaining = plan.steps[first_pending_index:]
                    original_count = len(original_remaining)

                    # 提取LLM修订说明：用于判断步骤减少是否为有意行为
                    # 当LLM明确说明取消原因时，应尊重其决策，不再恢复已取消的步骤
                    llm_revision_message = (updated_plan.message or "").strip()

                    # 批次 38: 步骤去重 — 移除与已完成步骤描述重复的新步骤
                    # 根因: 批次 37 E2E 发现 LLM 在 update_plan 时返回重复步骤
                    # (如步骤6和步骤11描述完全相同),导致任务进度显示混乱(已完成步骤显示⏳)
                    new_steps = self._deduplicate_steps(new_steps, plan.steps[:first_pending_index])
                    # step_type 继承兜底: LLM 在纯状态推进场景常省略 step_type 字段,
                    # 从原计划同ID步骤继承,保持执行阶段结构化判定的连续性
                    self._inherit_step_types(new_steps, plan.steps)

                    updated_steps = plan.steps[:first_pending_index]
                    updated_steps.extend(new_steps)
                    # 步骤保护：仅当LLM未提供修订说明时才保留原步骤作为兜底
                    # LLM提供修订说明表示步骤减少是有意行为（如"任务已完成，取消后续步骤"），
                    # 此时恢复已取消步骤会覆盖LLM的决策，导致已取消的任务被重复执行
                    steps_protected = False
                    if len(new_steps) < original_count and not llm_revision_message:
                        logger.warning(
                            f"Step count decreased after plan update with no revision note: {original_count} → {len(new_steps)}, "
                            f"possibly an abnormal response; preserving original unfinished steps as fallback"
                        )
                        preserved = plan.steps[first_pending_index + len(new_steps):]
                        for s in preserved:
                            if not s.done:
                                updated_steps.append(s)
                        steps_protected = True
                    # ID唯一性收敛(生产2356ed9c实锤): 已完成前缀与新步骤可能含
                    # 同id不同描述的重复(描述去重无法命中),同id保留最后出现者
                    updated_steps = self._collapse_duplicate_step_ids(updated_steps)
                    plan.steps = updated_steps

                    # 步骤保护生效时，实际计划未发生变更，无需输出修订说明
                    if not steps_protected:
                        steps_changed = self._detect_step_changes(original_remaining, new_steps)
                        revision_message = llm_revision_message
                        # 兜底机制：LLM未返回修订说明时，自动生成变更摘要
                        if steps_changed and not revision_message:
                            revision_message = self._build_revision_summary(original_remaining, new_steps) or ""
                        if steps_changed and revision_message:
                            logger.info(f"Plan revised, explaining changes to user: {revision_message[:80]}")
                            yield MessageEvent(message=revision_message)
                else:
                    # 全步骤完成时的任务延展(初始提交延续的静默丢弃缺陷修复):
                    # 最后一步完成→plan全done→first_pending=None,旧逻辑整块跳过,
                    # LLM规划的后续新步骤被静默吞掉→提前总结交付缺陷结果。
                    # 未完成新步骤是合法"任务延展"信号: 追加并继续执行;
                    # 空/全完成步骤视为任务收尾确认,保持原计划进入总结。
                    pending_new = [s for s in new_steps if not s.done]
                    if pending_new:
                        existing_ids = {s.id for s in plan.steps}
                        appended = [s for s in pending_new if s.id not in existing_ids]
                        if appended:
                            self._inherit_step_types(appended, plan.steps)
                            plan.steps.extend(appended)
                            logger.info(
                                f"LLM appended extension steps after all plan steps completed: {len(appended)} "
                                f"(e.g. {appended[0].description[:40]}...)"
                            )
                            revision_message = (updated_plan.message or "").strip()
                            if revision_message:
                                yield MessageEvent(message=revision_message)
                    else:
                        logger.debug("All plan steps completed and LLM added no new steps, proceeding to summary")

                yield PlanEvent(plan=plan, status=PlanEventStatus.UPDATED)
            else:
                yield event

    @staticmethod
    def _inherit_step_types(new_steps: List[Step], original_steps: List[Step]) -> None:
        """为新步骤继承原计划的结构化步骤类型

        LLM 在 update_plan 时可能省略 step_type 字段(尤其纯状态推进场景),
        缺失时从原计划同ID步骤继承;同ID未命中时按描述精确匹配兜底。
        继承失败(仍为None)不影响执行,verifier 会降级关键词启发式判定。

        Args:
            new_steps: LLM 返回的新步骤列表(原地填充缺失的step_type)
            original_steps: 更新前的原计划步骤列表(含已完成步骤,类型来源)
        """
        if not new_steps or not original_steps:
            return
        # 双索引: 同ID优先,描述精确匹配兜底(LLM 偶发重排步骤ID)
        types_by_id = {
            s.id: s.step_type for s in original_steps if s.step_type
        }
        types_by_desc = {
            s.description.strip(): s.step_type for s in original_steps if s.step_type
        }
        inherited_count = 0
        for step in new_steps:
            if step.step_type:
                continue
            source = types_by_id.get(step.id) or types_by_desc.get(step.description.strip())
            if source:
                step.step_type = source
                inherited_count += 1
        if inherited_count:
            logger.debug(f"step_type inheritance: {inherited_count} new steps inherited step type from the original plan")

    @staticmethod
    def _deduplicate_steps(new_steps: List[Step], completed_steps: List[Step]) -> List[Step]:
        """步骤去重 — 移除与已完成步骤描述重复的新步骤,以及新步骤内部的重复

        批次 38 修复: LLM 在 update_plan 时可能返回与已完成步骤描述完全相同的新步骤,
        导致任务进度显示混乱(已完成步骤显示⏳待进行)。

        去重策略:
        1. 收集已完成步骤的描述前缀(前50字符,避免长描述噪声)
        2. 过滤 new_steps,移除描述前缀与已完成步骤重复的步骤
        3. 同时检测 new_steps 内部的重复(保留首次出现的步骤)

        Args:
            new_steps: LLM 返回的新步骤列表
            completed_steps: 已完成的步骤列表(plan.steps[:first_pending_index])

        Returns:
            去重后的新步骤列表
        """
        # 1.收集已完成步骤的描述前缀(前50字符,截断长描述避免噪声)
        completed_prefixes: set = set()
        for s in completed_steps:
            if s.done and s.description:
                prefix = s.description.strip()[:50]
                if prefix:
                    completed_prefixes.add(prefix)

        # 2.过滤 new_steps: 移除与已完成步骤重复的,同时检测内部重复
        seen_prefixes: set = set()
        deduplicated: List[Step] = []
        removed_count = 0

        for s in new_steps:
            if not s.description:
                deduplicated.append(s)
                continue
            prefix = s.description.strip()[:50]
            # 与已完成步骤重复 → 移除
            if prefix in completed_prefixes:
                removed_count += 1
                logger.info(f"Step dedup: removed new step duplicating a completed step: {prefix[:30]}...")
                continue
            # 新步骤内部重复 → 移除
            if prefix in seen_prefixes:
                removed_count += 1
                logger.info(f"Step dedup: removed duplicate within new steps: {prefix[:30]}...")
                continue
            seen_prefixes.add(prefix)
            deduplicated.append(s)

        if removed_count > 0:
            logger.warning(f"Step dedup complete: removed {removed_count} duplicate steps, {len(deduplicated)} remaining")

        return deduplicated

    @staticmethod
    def _collapse_duplicate_step_ids(steps: List[Step]) -> List[Step]:
        """步骤ID唯一性收敛 — 同id保留最后出现者

        生产实锤(会话2356ed9c): LLM违约在update_plan响应中同时保留已完成步骤
        与同id重编号的新步骤(如 id=3[completed] + id=3[running]),描述去重
        (_deduplicate_steps 按描述前缀)无法命中同id不同描述的重复,穿透到
        最终plan.steps导致任务进度面板显示两个"执行中"的重复步骤。

        收敛语义: 保留最后出现者 — 新规划(重编号)语义覆盖旧残留;不改变
        无重复计划的任何行为。

        Args:
            steps: 组装后的完整步骤列表(含已完成前缀+新步骤)

        Returns:
            id唯一的新列表(无重复时原样返回)
        """
        last_index_by_id: dict = {}
        for idx, s in enumerate(steps):
            last_index_by_id[s.id] = idx
        if len(last_index_by_id) == len(steps):
            return steps
        collapsed = [steps[idx] for idx in sorted(last_index_by_id.values())]
        logger.warning(
            f"Step ID uniqueness convergence: duplicate step IDs detected ({len(steps)}→{len(collapsed)}), "
            f"keeping the last occurrence of each ID (LLM update_plan contract violation observed)"
        )
        return collapsed

    @staticmethod
    def _detect_step_changes(original_remaining: List[Step], new_steps: List[Step]) -> bool:
        """检测计划步骤是否发生实质性变更

        比较原始未完成步骤与新步骤，判断是否存在增删或描述修改。
        仅在实质性变更时返回True，避免状态推进时产生冗余的修订说明。

        Args:
            original_remaining: 更新前的未完成步骤列表
            new_steps: LLM返回的新步骤列表

        Returns:
            True表示步骤发生实质性变更，False表示仅状态推进
        """
        # 步骤数量变化 → 增删了步骤
        if len(original_remaining) != len(new_steps):
            return True
        # 逐步骤比较描述，任一不同即为实质性修改
        for orig, new in zip(original_remaining, new_steps):
            if orig.description.strip() != new.description.strip():
                return True
        return False

    @staticmethod
    def _build_revision_summary(original_remaining: List[Step], new_steps: List[Step]) -> Optional[str]:
        """当LLM未提供修订说明时，通过对比步骤变更自动生成修订摘要

        兜底机制：LLM可能不遵循提示词返回message字段，此时通过差异分析
        自动生成简明的变更说明，确保用户始终能了解计划修订内容。

        Args:
            original_remaining: 更新前的未完成步骤列表
            new_steps: LLM返回的新步骤列表

        Returns:
            修订摘要文本，无变更时返回None
        """
        if not PlannerAgent._detect_step_changes(original_remaining, new_steps):
            return None

        changes: List[str] = []
        orig_count = len(original_remaining)
        new_count = len(new_steps)

        # 步骤数量变化
        if new_count > orig_count:
            changes.append(f"新增{new_count - orig_count}个步骤")
        elif new_count < orig_count:
            changes.append(f"精简{orig_count - new_count}个步骤")

        # 步骤描述变化
        modified_count = 0
        for orig, new in zip(original_remaining, new_steps):
            if orig.description.strip() != new.description.strip():
                modified_count += 1
        if modified_count > 0:
            changes.append(f"调整{modified_count}个步骤描述")

        return "计划已修订：" + "，".join(changes) + "。"

    @staticmethod
    def _build_recovery_directive(failed_step: Step) -> str:
        """构建失败步骤的恢复决策指令

        当步骤FAILED时追加到update_plan的query中,引导LLM选择恢复策略:
        1. 重试: 修改步骤描述,提供替代执行方案(如换用其他工具或方法)
        2. 跳过: 将步骤标记为skipped,在后续步骤中弥补
        3. 终止: 如果是关键步骤且无法绕过,标记plan为无法完成

        Args:
            failed_step: 失败的步骤(包含error信息和retry_count)

        Returns:
            追加到query的恢复决策指令文本
        """
        error_brief = (failed_step.error or "未知错误")[:200]
        retry_info = f"(已自动重试{failed_step.retry_count}次)" if failed_step.retry_count > 0 else ""
        return (
            "\n\n⚠️ 上述步骤执行失败" + retry_info + f"。错误原因: {error_brief}\n"
            "请在更新计划时选择以下恢复策略之一:\n"
            "1. 重试: 修改步骤描述,提供替代执行方案(如换用其他工具或方法)\n"
            "2. 跳过: 将该步骤从后续步骤中移除,在后续步骤中弥补其缺失的功能\n"
            "3. 终止: 如果该步骤是关键步骤且无法绕过,在message中说明无法完成任务的原因\n"
            "请在更新后的steps中体现所选策略(如修改描述或删除该步骤),"
            "并在message中说明选择的策略和原因。"
        )

    @staticmethod
    def _build_prior_steps_context(plan: Plan, current_step_id: str) -> str:
        """构建前序步骤完成情况摘要(Batch 34 DRY重构,委托共享构建器)"""
        from app.domain.agents.context.step_context_builder import build_prior_steps_context
        return build_prior_steps_context(
            plan, current_step_id, context_type="planning",
            language=plan.language if is_reply_language_enabled() else None,
        )