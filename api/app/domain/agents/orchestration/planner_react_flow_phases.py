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

"""Planner→ReAct 流程：轮次准备与规划/执行/更新阶段编排。

承载 invoke 拆分出的轮次入口复位、上下文注入编排、会话恢复、
规划阶段、步骤执行与看门狗守卫、步骤后状态决策与计划更新阶段。
"""
import logging
from typing import AsyncGenerator, List, Tuple

from app.domain.agents.classification.task_type_classifier import classify_with_llm
from app.domain.agents.core.llm_tier_router import resolve_fast_llm
from app.domain.agents.delivery.failure_guidance import apply_guidance
from app.domain.agents.language import resolve_session_working_language
from app.domain.agents.orchestration.base_flow import FlowStatus
from app.domain.agents.orchestration.planner_react_flow_constants import (
    _DELIVERABLE_RETRY_MAX,
    _NON_RETRYABLE_ERROR_MARKER,
    _VERIFICATION_RETRY_MAX,
)
from app.domain.agents.orchestration.plan_update_policy import (
    MAX_CONSECUTIVE_SKIPS,
    should_skip_update_plan,
)
from app.domain.sessions.models.event import (
    BaseEvent,
    ErrorEvent,
    MessageEvent,
    PlanEvent,
    PlanEventStatus,
    TitleEvent,
    ToolEvent,
    ToolEventStatus,
)
from app.domain.sessions.models.message import Message
from app.domain.sessions.models.plan import ExecutionStatus
from app.domain.sessions.models.session import SessionStatus

logger = logging.getLogger(__name__)


class PlannerFlowPhaseMixin:
    """Planner→ReAct 流程的轮次准备与执行阶段职责"""

    async def _reset_round_state(self, message: Message) -> None:
        """新用户消息入口复位：工作语言、预算分类与轮次状态计数"""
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

    async def _prepare_phase_context(self) -> List[str]:
        """按固定顺序注入能力摘要/任务笔记/记忆/技能索引/选中技能与本地提示

        Returns:
            本轮显式选择的技能名列表（供 SkillEvent 回执）
        """
        await self._inject_capability_hints()
        # U5任务工作笔记: 每轮首步注入 goal/next/constraints(≤1200字),供Planner规划
        await self._inject_task_notes()
        await self._inject_memory_snapshot()
        await self._inject_skill_index()
        # 注入本轮显式选择的技能(/ 调用): 仅本轮上下文, 不安装/不执行脚本
        selected_skill_names = await self._inject_selected_skills()
        # 本地执行面动态提示: 会话内仅注入一次(S4按目标环境分叉)
        self._inject_local_env_hint()
        return selected_skill_names

    async def _load_session_or_raise(self):
        """读取会话，不存在时抛出 ValueError"""
        async with self._uow_factory() as uow:
            session = await uow.session.get_by_id(self._session_id)
        if not session:
            raise ValueError(f"会话[{self._session_id}]不存在, 请核实后尝试")
        return session

    async def _prepare_resumed_session(self, session, message: Message) -> None:
        """非空闲会话恢复：回滚、话题判定、压缩、历史补种与上下文注入"""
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

    async def _activate_session(self, session) -> None:
        """入口状态映射、会话置 RUNNING、计划加载与轮次基线记录"""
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

    async def _run_planning_phase(self, message: Message) -> AsyncGenerator[BaseEvent, None]:
        """PLANNING 阶段：调用 Planner 生成计划并产出标题/消息/计划事件"""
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

    async def _run_executing_phase(self, step, message: Message) -> AsyncGenerator[BaseEvent, None]:
        """EXECUTING 单步执行：指标统计、看门狗守卫、执行、压缩与后续状态决策"""
        logger.info(f"Planner&ReAct flow started executing step {step.id}: {step.description[:50]}...")
        # 可观测性: 步骤执行计数(含重试)
        if self._metrics_collector:
            self._metrics_collector.increment("step_count")
            if step.retry_count > 0:
                self._metrics_collector.increment("step_retry_count")

        # Q1进展监督: 每步执行前评估(规则层常开+fast档语义复核;
        # observe只告警,enforce命中注入一次性修正提示随本步query生效——
        # message浅拷贝注入,原始消息与memory语义不受污染;评估异常静默放行)
        effective_message, guard_events, aborted = await self._apply_watchdog_guard(step, message)
        for event in guard_events:
            yield event
        if aborted:
            # U5: 降级进入总结前先落一份工作笔记
            await self._persist_task_state()
            # U4: Watchdog降级进入总结前同样压缩+重建(每轮仅一次)
            await self._compress_on_phase_switch()
            return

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
        await self._decide_after_step(step)

    async def _apply_watchdog_guard(
            self, step, message: Message,
    ) -> Tuple[Message, List[BaseEvent], bool]:
        """步骤看门狗评估：返回生效消息、用户可见事件与是否中止本步

        Args:
            step: 当前计划步骤
            message: 本轮用户消息

        Returns:
            ``(effective_message, events, aborted)``；中止时已切换为 SUMMARIZING
        """
        effective_message = message
        events: List[BaseEvent] = []
        if self._watchdog is None:
            return effective_message, events, False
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
                    events.append(apply_guidance(ErrorEvent(
                        error=self._status_text(
                            "watchdog_terminated", reason=assessment.reason,
                        ),
                        error_code="WATCHDOG_TERMINATED",
                        retryable=True,
                        user_message=self._watchdog.build_user_notice(
                            assessment, self.plan.language or None,
                        ),
                    )))
                else:
                    events.append(MessageEvent(
                        role="assistant",
                        message=self._watchdog.build_user_notice(
                            assessment, self.plan.language or None,
                        ),
                    ))
                logger.warning(
                    f"Session [{self._session_id}] Watchdog intervention [{action}]: {assessment.reason}"
                )
                self.status = FlowStatus.SUMMARIZING
                return effective_message, events, True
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
        return effective_message, events, False

    async def _decide_after_step(self, step) -> None:
        """步骤完成后决定下一状态：失败溢出/强制重排/条件跳过/更新计划"""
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

    async def _run_updating_phase(self, step) -> AsyncGenerator[BaseEvent, None]:
        """UPDATING 阶段：调用 Planner 更新计划并回到执行状态"""
        logger.info("Planner&ReAct flow started updating plan")
        async for event in self.planner.update_plan(self.plan, step):
            yield event

        logger.info(f"Planner&ReAct flow state changed from {FlowStatus.UPDATING} to {FlowStatus.EXECUTING}")
        self.status = FlowStatus.EXECUTING
