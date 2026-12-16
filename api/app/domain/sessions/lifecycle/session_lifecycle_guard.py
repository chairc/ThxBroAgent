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

"""7.0巨类拆分收官组件: 会话生命周期守卫。

承接Runner原散落的生命周期职责(方法体逐字迁移,行为零变化):
- 启动心跳: 重置无事件超时计时器+前端"准备运行环境"反馈
- 进度发布器绑定: 长任务30s进度心跳(方案C,多副本安全)
- 事件消费侧效应: 标题更新/is_final写库+未读计数/WaitEvent状态置位
- 降级总结: LLM失败时基于已有工具结果生成兜底交付
- 终局副作用: 记忆/技能自动提取调度 + 指标快照输出与持久化

渐进拆分中间态: 依赖与状态经宿主Runner属性访问(self._r._xxx)——
保持既有测试patch注入语义(runner._put_and_add_event=AsyncMock等)。
"""
import asyncio
import logging
from typing import TYPE_CHECKING

from app.core.features import is_reply_language_enabled
from app.domain.sessions.models.event import Event, MessageEvent, TitleEvent, ToolEvent, ToolEventStatus, WaitEvent
from app.domain.sessions.models.session import SessionStatus
from app.domain.agents.language import (
    is_injected_user_text,
    pick_localized,
    resolve_session_working_language,
    resolve_working_language,
    status_text,
)
from app.domain.ports.task.task import Task

if TYPE_CHECKING:
    from app.domain.agents.runtime.agent_task_runner import AgentTaskRunner

logger = logging.getLogger(__name__)


class SessionLifecycleGuard:
    """会话生命周期守卫(宿主Runner回指模式,行为与拆分前字节级一致)"""

    def __init__(self, runner: "AgentTaskRunner") -> None:
        self._r = runner

    # ---------- 启动段(心跳与进度发布) ----------

    async def send_startup_heartbeat(self, task: Task) -> None:
        """发送启动心跳事件: 重置_consume_output_stream的无事件超时计时器,
        同时前端展示"正在准备运行环境"状态反馈。

        ensure_sandbox在高并发场景下可能耗时数十秒(40次自适应重试),
        若无事件产出则TASK_NO_EVENT_TIMEOUT(300s)会误判卡死并取消任务。
        心跳使用is_streaming=True: 仅推SSE不写DB,不污染会话历史,
        后续实际响应事件到达后前端自动替换此临时消息。
        异常容错: 心跳失败(Redis不可达等)仅记录日志,不阻断任务执行

        Args:
            task: 任务对象
        """
        try:
            uow_factory = getattr(self._r, "_uow_factory", None)
            session_id = getattr(self._r, "_session_id", "")
            language = None
            if uow_factory is not None and session_id:
                language = await resolve_session_working_language(uow_factory, session_id)
            await self._r._put_and_add_event(task, MessageEvent(
                role="assistant",
                message=status_text("prepare_env", language),
                is_streaming=True,
                # 结构化心跳标志: 文案随工作语言变化后仍由前端稳定过滤
                # 开关关闭(中文原文)时保持 false,与改造前事件字段逐值一致
                is_heartbeat=language is not None,
            ))
        except Exception as e:
            logger.warning(f"Failed to send heartbeat event (non-blocking for task): {str(e)}")

    def bind_shell_progress_publisher(self, task: Task) -> None:
        """绑定长任务进度发布器(方案C)

        ShellTool同步收割轮询与TaskCallbackTool的task_wait阻塞等待期间,
        每30秒发布一次进度心跳(走Redis Stream,多副本安全),任意副本上的
        SSE连接消费后重置无事件超时计时器,防止长任务(如沙箱内pip安装、
        大文件下载、MCP异步任务)被300s硬超时误杀。
        闭包捕获本次task,重复调用以最后一次绑定为准(与self._task同生命周期)。

        Args:
            task: 任务对象
        """
        async def _publish_shell_progress(progress_text: str) -> None:
            await self._r._put_and_add_event(task, MessageEvent(
                role="assistant",
                message=progress_text,
                is_streaming=True,
                # 心跳标志: 前端isHeartbeatMessage按标志过滤,不渲染为对话气泡
                is_heartbeat=True,
            ))
        # getattr防御: 部分单测绕过__init__构造实例(无_flow),此时绑定静默跳过
        flow = getattr(self._r, "_flow", None)
        if flow is not None:
            flow.bind_shell_progress_publisher(_publish_shell_progress)

    # ---------- 事件消费侧效应 ----------

    async def persist_event_side_effects(self, task: Task, event: Event) -> bool:
        """flow事件落库侧效应(标题/最终答案/未读数/等待状态)

        Returns:
            True表示收到WaitEvent,调用方应终止本轮任务循环
        """
        if isinstance(event, TitleEvent):
            async with self._r._uow_factory() as uow:
                await uow.session.update_title(self._r._session_id, event.title)
        elif isinstance(event, MessageEvent):
            # 仅 is_final=True 时写库（聚合后的完整内容），delta 事件仅通过
            # SSE 推送到前端，避免高频 DB 写入与未读计数错乱
            if getattr(event, "is_final", False):
                async with self._r._uow_factory() as uow:
                    await uow.session.update_latest_message(
                        self._r._session_id,
                        event.message,
                        event.created_at,
                    )
                    await uow.session.increment_unread_message_count(self._r._session_id)
        elif isinstance(event, WaitEvent):
            # 等待用户输入: 会话状态置WAITING并终止本轮执行
            async with self._r._uow_factory() as uow:
                await uow.session.update_status(self._r._session_id, SessionStatus.WAITING)
            return True
        return False

    # ---------- 降级交付 ----------

    async def emit_degraded_summary(self, task: Task, error: str) -> None:
        """LLM调用失败时，基于已有工具结果生成降级总结

        Args:
            task: 任务对象
            error: 错误信息
        """
        try:
            async with self._r._uow_factory() as uow:
                session = await uow.session.get_by_id(self._r._session_id)
            # 降级交付语言跟随会话内真实用户消息（开关关闭为中文）
            language = None
            if session and is_reply_language_enabled():
                history = [
                    e.message for e in session.events
                    if getattr(e, "role", "") == "user"
                    and isinstance(getattr(e, "message", None), str)
                    and not is_injected_user_text(e.message)
                ]
                language = resolve_working_language(None, history)
            interrupted = pick_localized("任务执行中断: ", "Task interrupted: ", language)
            no_tool_result = pick_localized(
                "未获取到有效工具结果。", "No valid tool results were captured.", language,
            )
            if not session or not session.events:
                summary = f"{interrupted}{error}\n\n{no_tool_result}"
            else:
                tool_events = [
                    e for e in session.events
                    if isinstance(e, ToolEvent) and e.status == ToolEventStatus.CALLED
                ]
                if not tool_events:
                    summary = f"{interrupted}{error}\n\n{no_tool_result}"
                else:
                    summary = f"{interrupted}{error}\n\n" + pick_localized(
                        "已获取的工具结果:\n", "Captured tool results:\n", language,
                    )
                    for i, event in enumerate(tool_events, 1):
                        result_text = ""
                        if event.function_result:
                            result_text = event.function_result.model_dump_json()[:200]
                        summary += f"{i}. {event.function_name}({event.function_args}): {result_text}...\n"
            await self._r._put_and_add_event(task, MessageEvent(
                role="assistant",
                message=summary,
                attachments=[],
                is_final=True,
            ))
        except Exception as e:
            logger.warning(f"Failed to generate degraded summary: {str(e)}")

    # ---------- 终局副作用 ----------

    def extract_memories(self) -> None:
        """M3可选档入口: 开关开启时fire-and-forget终局提取(自身全降级)"""
        try:
            from app.core.config import get_settings
            if not get_settings().memory_extraction_enabled or not getattr(self._r, "_planner_llm", None):
                return
            from app.domain.ports.runtime.providers import get_memory_extractor
            extractor = get_memory_extractor()
            if extractor is None:
                return
            config = getattr(self._r, "_agent_config", None)
            asyncio.get_running_loop().create_task(
                extractor(
                    self._r._uow_factory,
                    self._r._session_id,
                    self._r._planner_llm,
                    getattr(config, "memory_scope", "shared"),
                    getattr(config, "bot_id", ""),
                )
            )
        except Exception as e:
            logger.debug(f"Session[{self._r._session_id}] memory extraction scheduling failed (degraded, ignored): {e}")

    async def emit_metrics_snapshot(self) -> None:
        """会话结束指标快照输出(结构化日志+Redis持久化,全链路降级不阻断)"""
        # getattr防御: 部分单测绕过__init__构造实例(无_metrics),此时静默降级
        metrics = getattr(self._r, "_metrics", None)
        flow = getattr(self._r, "_flow", None)
        try:
            metrics.mark_session_end()
            # Batch 39 / 方向3: 合并工具预算使用报告到指标快照
            # budget_tracker 由 Flow 持有,此处提取使用报告作为 gauge 指标
            if flow and hasattr(flow, "_budget_tracker") and flow._budget_tracker:
                try:
                    budget_report = flow._budget_tracker.get_usage_report()
                    metrics.set_gauge("tool_budget_report", budget_report)
                except Exception as budget_err:
                    logger.debug(f"Session[{self._r._session_id}] budget report merge failed (degraded, ignored): {budget_err}")
            # Batch 40 / 方向2: 合并实验组标识到指标快照(供 A/B 分析)
            if flow and hasattr(flow, "_experiment_group"):
                metrics.set_gauge("experiment_group", flow._experiment_group)
            # Batch 40 / 方向3: 合并 shell 调用画像到指标快照
            if flow and hasattr(flow, "_shell_profiler"):
                try:
                    shell_profile = flow._shell_profiler.get_profile_summary()
                    metrics.set_gauge("shell_call_profile", shell_profile)
                except Exception as shell_err:
                    logger.debug(f"Session[{self._r._session_id}] shell profile merge failed (degraded, ignored): {shell_err}")
            metrics.log_snapshot()
            # Batch 40 / 方向2+3: 持久化指标到 Redis(供离线 A/B 分析 + 合并引导效果量化)
            try:
                from app.domain.observability.metrics.persister import MetricsPersister
                persister = MetricsPersister()
                experiment_group = getattr(flow, "_experiment_group", "default") if flow else "default"
                await persister.persist(self._r._session_id, metrics.snapshot(), experiment_group)
            except Exception as persist_err:
                logger.debug(f"Session[{self._r._session_id}] metrics persistence failed (degraded, ignored): {persist_err}")
        except Exception as metrics_err:
            logger.debug(f"Session[{self._r._session_id}] metrics snapshot output failed (degraded, ignored): {metrics_err}")