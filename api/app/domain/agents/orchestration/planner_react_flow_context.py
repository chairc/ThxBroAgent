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

"""Planner→ReAct 流程：运行期上下文与提示词注入。

负责历史对话补种、关键事实摘要、话题切换判定、交付物上下文与能力摘要注入；
不持有独立状态，全部读写原流程实例。
"""
import asyncio
import logging
import re
from typing import List, Optional

from app.core.features import is_reply_language_enabled
from app.domain.agents.language import pick_localized, resolve_working_language
from app.domain.memory.models.memory import Memory
from app.domain.sessions.models.event import MessageEvent
from app.domain.sessions.models.message import Message
from app.domain.sessions.models.session import SessionStatus
from app.domain.agents.orchestration.planner_react_flow_constants import (
    _HISTORY_SUMMARY_END_MARKER,
    _HISTORY_SUMMARY_MARKER,
    _MAX_DELIVERABLE_FILES,
    _MAX_HYDRATE_DIALOG_MESSAGES,
    _MAX_INJECT_LENGTH,
    _MAX_OSS_KEY_DISPLAY,
    _TOPIC_SHIFT_PROMPT_EN,
    _TOPIC_SHIFT_PROMPT_ZH,
    _TOPIC_SHIFT_TIMEOUT,
)

logger = logging.getLogger(__name__)


class PlannerFlowContextMixin:
    """Planner→ReAct 流程的上下文与提示词注入职责"""

    async def _inject_capability_hints(self) -> None:
        """注入 MCP/A2A/知识库延迟能力摘要（按能力可用性幂等注入）"""
        self._inject_mcp_summary()
        self._inject_a2a_hint()
        await self._inject_knowledge_hint()

    def _inject_mcp_summary(self) -> None:
        """延迟注入MCP工具摘要: 工具集变化时刷新Planner系统提示"""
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

    def _inject_a2a_hint(self) -> None:
        """延迟注入A2A能力摘要: 仅成功获取能力提示时注入一次"""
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

    async def _inject_knowledge_hint(self) -> None:
        """延迟注入知识库能力摘要（异步惰性查询，无库时零注入）"""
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

    async def _inject_memory_snapshot(self) -> None:
        """注入用户长期记忆冻结快照（会话内仅注入一次，Planner/ReAct 同步）"""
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

    async def _inject_skill_index(self) -> None:
        """注入个人技能索引（渐进披露，Planner/ReAct 同步，无技能时零注入）"""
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
