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

"""Planner→ReAct 流程：总结阶段与交付门禁。

负责 SUMMARIZING 阶段的沙箱扫描合并、附件门禁、验收判据核验、
summarize 事件转发与附件兜底、完成核对以及技能提炼建议。
"""
import logging
from typing import AsyncGenerator, List, Tuple

from app.core.features import CompletionGateMode, get_completion_gate_mode
from app.domain.agents.classification.skill_extract_judge import should_suggest_skill_extraction
from app.domain.agents.delivery.completion_gate import evaluate as evaluate_completion_gate
from app.domain.agents.delivery.deliverable_verifier import (
    VERDICT_FAILED,
    VERDICT_PASSED,
    VERDICT_UNVERIFIABLE,
    DeliverableVerifier,
    VerificationReport,
)
from app.domain.agents.orchestration.base_flow import FlowStatus
from app.domain.agents.orchestration.planner_react_flow_constants import (
    _DELIVERABLE_REQUIRED_TASK_TYPES,
    _DELIVERABLE_RETRY_MAX,
    _VERIFICATION_FAILURE_DISPLAY_LIMIT,
    _VERIFICATION_RETRY_MAX,
)
from app.domain.files.models.file import File
from app.domain.sessions.models.event import (
    BaseEvent,
    CompletionCheckEvent,
    ErrorEvent,
    MessageEvent,
    SandboxScanEvent,
    SkillSuggestionEvent,
)
from app.domain.sessions.models.message import Message
from app.domain.sessions.models.plan import Step

logger = logging.getLogger(__name__)


class PlannerFlowSummaryMixin:
    """Planner→ReAct 流程的总结阶段与交付门禁职责"""

    async def _run_summarizing_phase(self, message: Message) -> AsyncGenerator[BaseEvent, None]:
        """SUMMARIZING 阶段：文件收集 → 门禁 → 核验 → 交付 → 完成核对 → 技能建议"""
        logger.info("PlannerReAct flow started summarizing")

        # 交付物智能选择 — 从全量文件中筛选与最终答案相关的文件
        all_files, scan_events = await self._collect_summary_files()
        for event in scan_events:
            yield event

        gate_events, gate_retry = self._apply_deliverable_gate(all_files)
        for event in gate_events:
            yield event
        if gate_retry:
            return

        verification_events, verification_retry, blocking = await self._apply_verification_gate(all_files)
        for event in verification_events:
            yield event
        if verification_retry:
            return

        # 本轮最终回答全文(用于结束后判定是否值得提炼为技能)
        final_answer_text = ""
        async for event in self._deliver_summary(all_files):
            if (isinstance(event, MessageEvent)
                    and not getattr(event, "is_streaming", False)
                    and event.is_final
                    and not getattr(event, "is_thinking", False)
                    and event.message):
                final_answer_text = event.message
            yield event

        # U3 完成核对(warn): 只提示不阻断——本轮任务仍按原逻辑完成,
        # 仅把"尚未收口"的项汇总成可选事件交给前端折叠展示。
        # 判据未达直接复用上面的 blocking 结果(不重新解析/不改完成度文本启发);
        # 异步句柄/待回答/待审批在 flow 侧不可得, 由 evaluator 保留入参,
        # 供 runner 侧后续接线(本轮不涉及 runner 内部结构)。
        if get_completion_gate_mode() is CompletionGateMode.WARN:
            gate_blockers = evaluate_completion_gate(
                plan_steps=self.plan.steps if self.plan else [],
                unmet_criteria=blocking or [],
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

    async def _collect_summary_files(self) -> Tuple[List[str], List[BaseEvent]]:
        """收集本轮交付物：session.files 合并沙箱扫描并生成扫描事件

        始终扫描沙箱并合并(治本: shell_execute生成的文件不在session.files中):
        LLM通过shell_execute运行脚本生成PPT/MD等交付物不经过write_file,
        因此不被session.files追踪; 扫描发现的新文件通过 SandboxScanEvent 回传。
        轮次基线生效时以本轮扫描结果为准，排除上一轮遗留文件。

        Returns:
            ``(all_files, scan_events)``
        """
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
        events: List[BaseEvent] = []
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
                events.append(SandboxScanEvent(file_paths=new_files))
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
                events.append(SandboxScanEvent(file_paths=new_files))
            # 合并: session.files + 沙箱扫描结果(去重保序,沙箱扫描结果优先)
            all_files = list(dict.fromkeys(scanned + all_files))
        return all_files, events

    def _apply_deliverable_gate(self, all_files: list[str]) -> Tuple[List[BaseEvent], bool]:
        """批次45 附件门禁：强制交付物任务 0 文件时回退 EXECUTING 追加生成步骤

        Args:
            all_files: 当前收集到的交付物路径列表

        Returns:
            ``(events, retry)``；``retry`` 为 True 表示已切回 EXECUTING
        """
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
            events: List[BaseEvent] = [MessageEvent(
                role="assistant",
                message=self._status_text("deliverable_retry"),
            )]
            # 追加确定性生成步骤(省一次update_plan LLM调用,描述已明确)
            self.plan.steps.append(
                Step(description=self._status_text("deliverable_step"))
            )
            self.status = FlowStatus.EXECUTING
            return events, True
        return [], False

    async def _apply_verification_gate(
            self, all_files: list[str],
    ) -> Tuple[List[BaseEvent], bool, List[str]]:
        """Q2 交付验证环：判据核验并在未达时触发修复或降级提示

        Args:
            all_files: 当前交付物路径列表

        Returns:
            ``(events, retry, blocking)``；``retry`` 为 True 表示已切回 EXECUTING
        """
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
        events: List[BaseEvent] = []
        if blocking:
            shown = "; ".join(blocking[:_VERIFICATION_FAILURE_DISPLAY_LIMIT])
            if self._verification_retry_count < _VERIFICATION_RETRY_MAX:
                self._verification_retry_count += 1
                logger.warning(
                    f"Session [{self._session_id}] delivery verification loop triggered: "
                    f"{len(blocking)} criteria unmet, "
                    f"reverting to EXECUTING to append a fix step (attempt {self._verification_retry_count})"
                )
                events.append(MessageEvent(
                    role="assistant",
                    message=self._status_text("verification_retry"),
                ))
                self.plan.steps.append(Step(
                    description=self._status_text(
                        "verification_retry_step", criteria=shown,
                    )
                ))
                self.status = FlowStatus.EXECUTING
                return events, True, blocking
            # 修复超限: 降级交付,未达项在时间线明示(不阻塞summarize)
            logger.warning(
                f"Session [{self._session_id}] delivery verification loop fix limit exceeded ({_VERIFICATION_RETRY_MAX}), "
                f"degraded delivery; unmet: {shown}; unverifiable: {criteria_report.unverifiable_count}"
            )
            events.append(MessageEvent(
                role="assistant",
                message=(
                    self._status_text("verification_degraded", criteria=shown)
                    + (f";{unverifiable_note}" if unverifiable_note else "")
                ),
            ))
        elif unverifiable_note:
            # 无硬失败但有无法判定项: 不阻断交付,但结果必须对用户可见
            logger.warning(
                f"Session [{self._session_id}] delivery verification loop has unverifiable criteria "
                f"({criteria_report.unverifiable_count}), delivering as-is"
            )
            events.append(MessageEvent(
                role="assistant",
                message=self._status_text(
                    "verification_unverifiable", note=unverifiable_note,
                ),
            ))
        return events, False, blocking

    async def _deliver_summary(self, all_files: list[str]) -> AsyncGenerator[BaseEvent, None]:
        """交付核心：筛选/校验交付物、转发 summarize 事件、失败与缺附件兜底"""
        # SUMMARIZING 核心交付逻辑(终极异常兜底: 文件筛选/校验/summarize任一环节抛异常时,
        # 仍须交付已有文件,严禁0附件结束会话。根因: 历史会话因Step未导入/校验抛错/
        # summarize流式异常等导致整个SUMMARIZING块崩溃,异常传播到AgentTaskRunner._emit_degraded_summary,
        # 该方法attachments=[],导致用户"没有最终交付、没有返回交付内容及文件")
        try:
            relevant_files = await self._prepare_summary_files(all_files)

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
            yield MessageEvent(
                role="assistant",
                message=fallback_message,
                attachments=fallback_attachments,
                is_streaming=False,
                is_final=True,
            )

    async def _prepare_summary_files(self, all_files: list[str]) -> list[str]:
        """交付物智能筛选与交付前校验清单

        Args:
            all_files: 全量候选交付物路径

        Returns:
            校验后用于 summarize 的有效交付物路径列表
        """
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
        return relevant_files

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
