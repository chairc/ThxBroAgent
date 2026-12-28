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

"""ReAct 单步骤执行的事件处理与状态收口。

承载 _execute_step_impl 拆出的事件分发：message_ask_user 反问等待、
message_notify_user 气泡、工具进度/挂起/登录失效、最终消息解析与幻觉门禁、
批量完整性重试、错误重试判定与循环结束兜底，以及步骤事件/进度辅助。
"""
import logging
from dataclasses import dataclass
from typing import AsyncGenerator, List, Optional, Tuple

from app.core.features import is_reply_language_enabled
from app.domain.agents.language import pick_localized
from app.domain.agents.delivery.batch_verifier import verify_batch_completeness
from app.domain.agents.delivery.tool_call_verifier import (
    build_missing_tool_error,
    is_pure_summary_step,
    step_references_remote_tools_only,
    step_requires_tool_call,
)
from app.domain.agents.delivery.delivery_json_sanitizer import sanitize_delivery_json
from app.domain.agents.orchestration.react_agent_constants import (
    _FORCE_ROUND_NARRATION_EN,
    _FORCE_ROUND_NARRATION_ZH,
    _MAX_RETRY_COUNT,
    _NON_RETRYABLE_ERROR_MARKERS,
)
from app.domain.agents.orchestration.react_agent_events import (
    _build_ask_message,
    _is_followup_inquiry,
    _is_likely_question,
)
from app.domain.agents.tools.async_handle import (
    build_user_visible_wait_notice,
    is_async_suspend_result,
)
from app.domain.sessions.models.event import (
    BaseEvent,
    ErrorEvent,
    MessageEvent,
    StepEvent,
    StepEventStatus,
    ToolEvent,
    ToolEventStatus,
    WaitEvent,
)
from app.domain.sessions.models.message import Message
from app.domain.sessions.models.plan import ExecutionStatus, Plan, Step

logger = logging.getLogger(__name__)


@dataclass
class _StepRuntime:
    """单步骤执行上下文（每次 _execute_step_impl 新建，重试期间累加）"""

    plan: Plan
    step: Step
    message: Message
    language: Optional[str]
    query: str
    image_urls: List[str]
    tool_call_count: int = 0
    no_tool_retry_done: bool = False
    force_tool_choice: Optional[str] = None
    step_tool_called: bool = False
    last_progress: int = 0


class ReActStepMixin:
    """ReAct 单步骤执行事件处理职责"""

    def _build_initial_step_query(
            self, plan: Plan, step: Step, message: Message, language: Optional[str],
    ) -> str:
        """构建首次执行 query，异步工具开关开启时追加长任务引导"""
        # 1.构建初始执行query
        # 外置: 专业能力关键词从AgentConfig注入,运维可通过config.yaml调整
        query = self._build_execution_query(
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
        return query

    def _handle_tool_event(
            self, runtime: _StepRuntime, event: ToolEvent,
    ) -> Tuple[List[BaseEvent], str]:
        """分发工具事件：反问/简报跳过原事件，挂起/登录失效透传后返回，其余透传"""
        if event.function_name == "message_ask_user":
            events, action = self._handle_ask_user_event(runtime, event)
            return events, "return_no_event" if action == "return" else "skip"
        if event.function_name == "message_notify_user":
            events, _action = self._handle_notify_user_event(runtime, event)
            return events, "skip"
        if event.status == ToolEventStatus.CALLED:
            events, action = self._handle_tool_called_event(runtime, event)
            return events, "return_with_event" if action == "return" else "pass"
        return [], "pass"

    def _handle_ask_user_event(
            self, runtime: _StepRuntime, event: ToolEvent,
    ) -> Tuple[List[BaseEvent], Optional[str]]:
        """处理 message_ask_user 事件：反问气泡或等待事件（声明/跟进文本跳过）"""
        step = runtime.step
        ask_text = (event.function_args.get("text") or "").strip()
        events: List[BaseEvent] = []
        if event.status == ToolEventStatus.CALLING:
            if ask_text:
                # is_ask=True: 前端豁免"执行期中间正文收纳",提问必须
                # 显示在主时间线(收纳进步骤卡小字会致WAITING看不到问题)
                # 候选答案仅在开关开启时透传, 关闭态事件与改造前一致
                events.append(_build_ask_message(
                    ask_text,
                    event.function_args.get("options"),
                ))
            else:
                # 空文本调用不产出MessageEvent,避免空消息污染事件流
                logger.warning(
                    f"Step [{step.id}] message_ask_user called with empty text, "
                    f"skipping message output (args: {event.function_args})"
                )
            return events, None
        if event.status == ToolEventStatus.CALLED:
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
                    return events, None
                # 正常路径:有提问文本且语义为提问时进入WAITING等待用户回复
                events.append(WaitEvent(reason=ask_text))
                return events, "return"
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
        return events, None

    def _handle_notify_user_event(
            self, runtime: _StepRuntime, event: ToolEvent,
    ) -> Tuple[List[BaseEvent], Optional[str]]:
        """处理 message_notify_user 事件：CALLING 简报转聊天气泡，不下发工具事件"""
        step = runtime.step
        notify_text = (event.function_args.get("text") or "").strip()
        if event.status == ToolEventStatus.CALLING:
            if notify_text:
                return [MessageEvent(role="assistant", message=notify_text)], None
            logger.warning(
                f"Step [{step.id}] message_notify_user called with empty text, "
                f"skipping notification bubble output (args: {event.function_args})"
            )
        return [], None

    def _handle_tool_called_event(
            self, runtime: _StepRuntime, event: ToolEvent,
    ) -> Tuple[List[BaseEvent], Optional[str]]:
        """处理工具 CALLED 事件：挂起等待、登录失效等待或进度推进"""
        plan, step, language = runtime.plan, runtime.step, runtime.language
        # E3异步工具事件化: task_wait返回挂起标记 → 步骤转ASYNC_WAITING,
        # 会话进入WAITING(复用既有续接链路),后台任务完成事件回流后
        # 由SessionWakeService自动唤醒续接;用户无需回复(显式提示防误解)
        if event.function_name == "task_wait" and is_async_suspend_result(
                event.function_result,
        ):
            task_id = ""
            if isinstance(event.function_result.data, dict):
                task_id = str(event.function_result.data.get("task_id") or "")
            step_event = self._make_step_event(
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
            return [
                step_event,
                MessageEvent(role="assistant", message=wait_notice),
                WaitEvent(
                    async_handles=[{"task_id": task_id}] if task_id else [],
                    reason=wait_notice,
                ),
            ], "return"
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
            return [
                MessageEvent(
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
                ),
                WaitEvent(
                    reason=pick_localized(
                        "业务系统登录状态已过期,需重新登录后继续",
                        "The business system login has expired; log in again to continue",
                        step_language,
                    ),
                ),
            ], "return"
        runtime.tool_call_count += 1
        progress = self._estimate_step_progress(runtime.tool_call_count)
        # 进度去重: progress 值未变化时不产出新 StepEvent
        # 长步骤在 progress 触顶(如90%)后,后续工具调用的 progress 不变,
        # 跳过冗余事件产出,减少 SSE 推送和 DB 持久化负担
        if progress != runtime.last_progress:
            runtime.last_progress = progress
            return [self._make_step_event(
                step, StepEventStatus.STARTED,
                progress=progress,
                message=pick_localized(
                    f"执行中(已完成{runtime.tool_call_count}次工具调用)",
                    f"Running ({runtime.tool_call_count} tool calls completed)",
                    language,
                ),
            )], None
        return [], None

    def _maybe_retry_without_tools(self, runtime: _StepRuntime, tool_called: bool) -> bool:
        """首次无工具调用时注入引导并重试（纯总结豁免/远程步骤条件收敛）"""
        if tool_called or runtime.no_tool_retry_done:
            return False
        plan, step = runtime.plan, runtime.step
        # 工具调用保障: 首次未调用工具时注入引导重试一次
        # 豁免场景: 纯总结呈现类步骤(整理已有数据并回复用户)无需调用工具,直接接受结果
        # 判定优先级: Planner结构化step_type > 关键词启发式(三层判定引擎)
        if is_pure_summary_step(step.description, step.step_type):
            # 纯总结呈现类步骤: 前序步骤已获取数据,本步骤仅需整理呈现,无需重复调用工具
            logger.info(
                f"Step [{step.id}] pure summary/presentation step called no tools, retry exempted and result accepted directly"
            )
            return False
        if step_references_remote_tools_only(step.description):
            # 远程调用类步骤收敛豁免: 注入条件性引导重试,但不强制tool_choice
            # 生产92f6e9d6回归实证: 前序步骤已完成导出+轮询+下载,冗余的
            # "轮询查询任务状态"远程步骤LLM依据前序上下文直接作答属正常收敛;
            # 强制tool_choice=required迫使LLM重复轮询同一MCP工具。
            # 条件式引导保留防偷懒语义: 数据已齐→直接呈现;数据不足→仍需调用远程工具。
            logger.info(
                f"Step [{step.id}] remote-call step called no tools, "
                f"injecting conditional convergence guidance retry (no forced tool_choice)"
            )
            runtime.no_tool_retry_done = True
            runtime.query = self._build_execution_query(
                plan, step, runtime.message,
                special_capability_keywords=self._agent_config.special_capability_keywords,
            ) + self._build_remote_convergence_guidance(
                plan.language if is_reply_language_enabled() else None
            )
            # 保持force_tool_choice=None: 收敛作答合法,强制会迫使重复轮询远程系统
            return True
        logger.info(f"Step [{step.id}] first execution called no tools, injecting guidance retry and forcing tool call")
        runtime.no_tool_retry_done = True
        runtime.query = self._build_execution_query(
            plan, step, runtime.message,
            special_capability_keywords=self._agent_config.special_capability_keywords,
        ) + self._build_no_tool_retry_guidance(
            step.description, self._agent_config.special_capability_keywords,
            plan.language if is_reply_language_enabled() else None,
        )
        # 重试时强制tool_choice="required"确保产出tool_calls
        # LLM在json_object模式下倾向输出JSON content而非tool_calls,
        # 对所有步骤(含非多模态)统一强制工具调用,防止LLM跳过工具直接返回结果
        runtime.force_tool_choice = "required"
        return True

    def _reject_hallucinated_completion(self, runtime: _StepRuntime) -> List[BaseEvent]:
        """工具调用幻觉门禁：动作类步骤未调用工具却声明完成 → 拒绝并标记失败"""
        step = runtime.step
        if (
            not runtime.step_tool_called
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
                runtime.plan.language if is_reply_language_enabled() else None,
            )
            step_event = self._make_step_event(
                step, StepEventStatus.FAILED,
                progress=runtime.last_progress,
                message=pick_localized(
                    "步骤未调用工具即声明完成,已拒绝(防止工具调用幻觉)",
                    "The step claimed completion without calling any tool; "
                    "rejected (tool-call hallucination guard)",
                    runtime.language,
                ),
            )
            return [step_event, ErrorEvent(error=step.error)]
        return []

    async def _apply_step_result(self, runtime: _StepRuntime, event: MessageEvent) -> None:
        """解析最终消息 JSON 并写入步骤结果，解析失败按规则降级"""
        step = runtime.step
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
                runtime.step_tool_called
                or not step_requires_tool_call(step.description, step.step_type)
                or step_references_remote_tools_only(step.description)
            )
            step.result = event.message[:2000] if event.message else pick_localized(
                "任务执行完成（结果解析降级）",
                "Task completed (result parsing degraded)",
                runtime.language,
            )

    def _check_batch_completeness(self, runtime: _StepRuntime) -> bool:
        """批量任务完整性校验门禁：不完整且未重试则注入强制轮重试"""
        # 批量任务完整性校验门禁(复用no_tool_retry_done,每步最多一次重试)
        # 修复: 原代码在step.result尚未设置时调用verify_batch_completeness,
        #   导致count_completed_items始终返回0(attachments/result均为空),
        #   无罪推定逻辑(completed==0 and step.result)因step.result为空而失效,
        #   误报"目标N项完成0项",LLM被强制重试浪费多轮token(会话6a9c2c12根因)。
        #   现移到step.result解析之后,确保校验时step.result和attachments已填充,
        #   无罪推定可正确生效。
        step = runtime.step
        language = runtime.language
        is_complete, guidance = verify_batch_completeness(step, language)
        if not is_complete and not runtime.no_tool_retry_done:
            logger.warning(f"Step [{step.id}] batch task completeness check failed: {guidance}")
            runtime.no_tool_retry_done = True
            runtime.query = self._build_execution_query(
                runtime.plan, step, runtime.message,
                special_capability_keywords=self._agent_config.special_capability_keywords,
            ) + "\n\n" + guidance + "\n\n" + pick_localized(
                _FORCE_ROUND_NARRATION_ZH, _FORCE_ROUND_NARRATION_EN, language,
            )
            runtime.force_tool_choice = "required"
            # 重试前重置步骤状态(上方已设置COMPLETED,需回退为RUNNING)
            step.status = ExecutionStatus.RUNNING
            return True
        # 部分完成附警告(允许COMPLETED但标记,供前端/日志可观测)
        if not is_complete and guidance:
            step.result = f"⚠️ {guidance}\n\n{step.result}" if step.result else guidance
        return False

    def _complete_step_events(self, runtime: _StepRuntime) -> List[BaseEvent]:
        """步骤完成事件与中间消息（末步可晋升时抑制中间气泡）"""
        step = runtime.step
        # 步骤完成时 progress=100,前端据此完成进度条
        events: List[BaseEvent] = [self._make_step_event(step, StepEventStatus.COMPLETED, progress=100)]
        if step.result:
            # 步骤结果消息清洗: 步骤JSON解析降级时step.result为LLM原文,
            # 可能残留交付JSON块, 剥离防止中间消息泄漏结构化数据
            cleaned_result, _ = sanitize_delivery_json(step.result)
            if self._is_promotable_final_answer(runtime.plan, step, cleaned_result):
                # 末步结果即完整答案(无附件交付): 不输出中间气泡,
                # 由汇总阶段原样作为最终消息交付一次,根治"同一内容输出两遍"
                self._promoted_final_answer = cleaned_result
                logger.info(
                    f"Step [{step.id}] is the final step and its result is a complete answer, "
                    f"skipping intermediate bubble and promoting to final message ({len(cleaned_result)} chars)"
                )
            else:
                events.append(MessageEvent(role="assistant", message=cleaned_result))
        return events

    async def _handle_final_message_event(
            self, runtime: _StepRuntime, event: MessageEvent, tool_called: bool,
    ) -> Tuple[List[BaseEvent], Optional[str]]:
        """处理非思考最终消息：无工具重试 → 幻觉门禁 → 结果解析 → 批量校验 → 完成"""
        if self._maybe_retry_without_tools(runtime, tool_called):
            return [], "retry"
        guard_events = self._reject_hallucinated_completion(runtime)
        if guard_events:
            return guard_events, "return"
        await self._apply_step_result(runtime, event)
        if self._check_batch_completeness(runtime):
            return [], "retry"
        return self._complete_step_events(runtime), None

    def _handle_error_event(
            self, runtime: _StepRuntime, event: ErrorEvent,
    ) -> Tuple[List[BaseEvent], Optional[str]]:
        """处理错误事件：可重试时注入失败原因重试，否则标记失败等待 Planner 决策"""
        step = runtime.step
        step.status = ExecutionStatus.FAILED
        step.error = event.error
        step.retry_count += 1

        if self._can_retry_step(step):
            logger.warning(
                f"Step [{step.id}] failed on attempt {step.retry_count}, auto-retrying: {event.error[:100]}"
            )
            # 失败重试时保持上次进度,前端可看到中断位置
            events: List[BaseEvent] = [self._make_step_event(
                step, StepEventStatus.FAILED,
                progress=runtime.last_progress,
                message=pick_localized(
                    f"步骤失败(将重试{step.retry_count}/{_MAX_RETRY_COUNT}): "
                    f"{event.error[:100]}",
                    f"Step failed (retrying {step.retry_count}/{_MAX_RETRY_COUNT}): "
                    f"{event.error[:100]}",
                    runtime.language,
                ),
            )]
            # 构建重试query(注入失败原因,引导LLM换策略)
            runtime.query = self._build_execution_query(
                runtime.plan, step, runtime.message, failure_error=event.error,
                special_capability_keywords=self._agent_config.special_capability_keywords,
            )
            step.status = ExecutionStatus.RUNNING
            return events, "retry"
        # 不可重试或重试耗尽: 返回失败,交由Planner决策
        return [self._make_step_event(step, StepEventStatus.FAILED)], None

    async def _finalize_unsettled_step(self, runtime: _StepRuntime) -> AsyncGenerator[BaseEvent, None]:
        """循环结束后收口：未显式完成/失败的步骤按幻觉门禁或降级完成处理"""
        # 4.循环迭代完成后，若步骤未被显式标记则降级为完成
        step = runtime.step
        if step.status in (ExecutionStatus.COMPLETED, ExecutionStatus.FAILED):
            return
        # 工具调用幻觉防护: 动作类步骤迭代结束未调用工具 → 标记 FAILED
        # 覆盖 invoke 循环因 max_iterations 或异常退出但未产出 MessageEvent 的场景
        # 远程调用类步骤豁免: 前序步骤已获取数据时收敛作答合法(92f6e9d6回归)
        if (
            not runtime.step_tool_called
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
                runtime.plan.language if is_reply_language_enabled() else None,
            )
            yield self._make_step_event(
                step, StepEventStatus.FAILED,
                progress=runtime.last_progress,
                message=pick_localized(
                    "步骤迭代结束未调用工具,标记失败(防止工具调用幻觉)",
                    "The step ended without calling any tool; marked failed "
                    "(tool-call hallucination guard)",
                    runtime.language,
                ),
            )
            return
        step.status = ExecutionStatus.COMPLETED
        if not step.result:
            step.success = True
            step.result = pick_localized(
                "任务执行完成（Agent迭代结束未生成结构化结果）",
                "Task completed (the agent loop ended without a structured result)",
                runtime.language,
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

