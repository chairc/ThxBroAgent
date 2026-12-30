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

"""7.0巨类拆分(AgentTaskRunner → 协作组件): 取消协调器。

承接Runner原散落的跨副本停止职责(方法体逐字迁移,行为零变化):
- 停止感知(节流): session级停止标记 + task级取消标记双层合并判定
- 取消来源分类: 真实取消(用户/跨副本停止) vs 内部取消泄漏(库anyio逸出)
- 取消兜底收尾: 分类 → 清理 → 终止事件写入(DoneEvent/ErrorEvent) → 状态收敛

渐进拆分中间态: 停止检查器/节流时间戳/事件写出经宿主Runner属性
(self._r._xxx)——保持既有测试注入语义(runner._stop_checker=mock、
runner._put_and_add_event=AsyncMock)与行为字节级一致。
"""
import asyncio
import logging
import time
from typing import TYPE_CHECKING

from app.domain.sessions.models.event import DoneEvent, ErrorEvent
from app.domain.sessions.models.session import SessionStatus
from app.domain.ports.task.task import Task
from app.domain.agents.delivery.failure_guidance import apply_guidance
from app.domain.agents.language import active_language, pick_localized

if TYPE_CHECKING:
    from app.domain.agents.runtime.agent_task_runner import AgentTaskRunner

logger = logging.getLogger(__name__)

STOP_CHECK_INTERVAL_SECONDS = 1.0  # 跨副本停止标记检查节流间隔(秒)


class CancellationCoordinator:
    """跨副本停止与取消收尾协调器(宿主Runner回指模式,行为与拆分前字节级一致)"""

    def __init__(self, runner: "AgentTaskRunner") -> None:
        self._r = runner

    async def check_stop_requested(self) -> bool:
        """跨副本停止感知: 节流检查会话是否被请求停止(双层标记合并判定)

        1. session级标记(stop_checker注入): 覆盖stop_session/task=None分支,
           agent_service._is_stop_requested提供进程内快路径+Redis跨实例慢路径
        2. task级标记(task.is_cancel_requested): 覆盖所有task.cancel()调用点
           (stop_session/无事件超时/chat异常等),只读代理写入标记由执行副本感知

        节流: 高频事件流(流式delta每秒数十条)下限制检查频率,
        距上次检查不足STOP_CHECK_INTERVAL_SECONDS时直接跳过。
        容错: 任一检查异常均视为未停止(不阻断任务,与降级语义一致)。
        """
        now = time.monotonic()
        if now - self._r._last_stop_check_at < STOP_CHECK_INTERVAL_SECONDS:
            return False
        self._r._last_stop_check_at = now

        # 1.session级标记
        if self._r._stop_checker is not None:
            try:
                if bool(await self._r._stop_checker(self._r._session_id)):
                    return True
            except Exception as e:
                logger.warning(f"Session[{self._r._session_id}] stop flag check error (treating as not stopped): {e}")

        # 2.task级标记(防御性getattr: 兼容旧Task实现与测试mock,非bool返回值视为未取消)
        if self._r._task is not None:
            check = getattr(self._r._task, "is_cancel_requested", None)
            if check is not None:
                try:
                    flag = check()
                    if asyncio.iscoroutine(flag):
                        flag = await flag
                    if flag is True:
                        return True
                except Exception as e:
                    logger.debug(f"Session[{self._r._session_id}] task cancel flag check error (treating as not stopped): {e}")

        return False

    async def is_genuine_cancellation(self, task: Task) -> bool:
        """判定任务取消是否由显式停止请求引发(区分真实取消与内部取消泄漏)

        真实取消的两种来源均会留下跨副本标记,据此判定:
        1. session级标记(stop_checker注入): 覆盖stop_session(本副本/跨副本均写此标记)
        2. task级标记(task.is_cancel_requested): 覆盖只读代理跨副本cancel场景

        两者均无 → 内部取消泄漏: 库内部(如MCP/A2A初始化的anyio cancel scope、
        asyncio原语)异常逸出CancelledError,并非用户停止意图。
        生产会话624b4eb8根因: 任务启动阶段内部取消被误判为正常取消,
        静默写DoneEvent致前端无感知失败。此方法供取消处理器分类处置。

        容错: 检查异常时按"真实取消"处理(保守降级维持既有静默语义,
        避免用户主动停止被误报为异常中断)。

        Args:
            task: 任务对象
        """
        # 1.session级标记(getattr防御: 部分单测绕过__init__构造实例,与_metrics同款策略)
        stop_checker = getattr(self._r, "_stop_checker", None)
        if stop_checker is not None:
            try:
                if bool(await stop_checker(self._r._session_id)):
                    return True
            except Exception as e:
                logger.warning(f"Session[{self._r._session_id}] cancellation source check error (session-level, treating as genuine cancellation): {e}")
                return True

        # 2.task级标记(防御性getattr,与check_stop_requested同款兼容策略)
        check = getattr(task, "is_cancel_requested", None)
        if check is not None:
            try:
                flag = check()
                if asyncio.iscoroutine(flag):
                    flag = await flag
                if flag is True:
                    return True
            except Exception as e:
                logger.warning(f"Session[{self._r._session_id}] cancellation source check error (task-level, treating as genuine cancellation): {e}")
                return True

        return False

    async def handle_task_cancellation(
            self, task: Task, cancel_exc_info=None,
    ) -> None:
        """任务取消的兜底收尾(独立Task执行,抵御二次取消)

        职责链: 取消来源分类 → 后台任务/浏览器清理 → 终止事件写入 → 状态收敛。
        - 真实取消(用户停止/跨副本停止): DoneEvent,维持静默收尾语义
        - 内部取消泄漏(库anyio cancel scope等逸出): ERROR日志(含取消现场堆栈)+
          ErrorEvent,前端可见可重试(生产会话624b4eb8根因的可见化语义)
        逐段容错: 任一环节失败仅告警不阻断后续,终止事件写入作为最后动作尽力执行。
        整体由调用方shield化调度: 本方法自身的await不再受宿主任务二次取消影响
        (生产cb362859: 处理器在首个await被二次取消击穿,导致全链路静默)。

        Args:
            task: 任务对象
            cancel_exc_info: 取消异常信息
        """
        try:
            genuine_cancel = await self._r._is_genuine_cancellation(task)
        except Exception as e:
            # 分类器异常按泄漏处理(可见化优先于静默): 宁可多报一次异常中断,
            # 不可再制造无响应静默路径
            genuine_cancel = False
            logger.warning(f"Session[{self._r._session_id}] cancellation source check error (treating as internal leak): {e}")
        if genuine_cancel:
            logger.info("AgentTaskRunner task run cancelled")
        else:
            logger.error(
                f"Session[{self._r._session_id}] task[{task.id}] cancelled without a stop request"
                f"(suspected internal library cancellation leak, see stack for details)",
                exc_info=cancel_exc_info or True,
            )
        # 跨副本停止: 后台任务/浏览器清理在发起副本对只读代理是空操作,
        # 执行副本自我终止时补齐(本副本路径stop_session已执行,幂等重入安全)
        try:
            await self._r.cancel_background_tasks()
            await self._r.cleanup_browser()
        except Exception as e:
            logger.warning(f"Session[{self._r._session_id}] cancellation cleanup error (non-blocking for termination event write): {e}")
        # 真实取消→DoneEvent(用户主动停止,前端静默收尾);
        # 内部泄漏→ErrorEvent(执行失败,前端可见可重试, C1结构化错误恢复)
        language = active_language()
        end_event = DoneEvent() if genuine_cancel else apply_guidance(ErrorEvent(
            error=pick_localized(
                "任务执行被异常中断,请重试",
                "The task was interrupted unexpectedly; please retry",
                language,
            ),
            error_code="INTERNAL", retryable=True,
            user_message=pick_localized(
                "任务执行被异常中断，此前已完成的工作不受影响。"
                "可点击\"重试本轮\"重新执行；若反复中断，请检查网络后稍后再试。",
                "The task was interrupted unexpectedly; previously completed work is preserved. "
                "Click \"Retry this round\" to run it again; if it keeps being interrupted, "
                "check your network and retry later.",
                language,
            ),
        ), language=language)
        try:
            await self._r._put_and_add_event(task, end_event)
        except Exception as e:
            logger.error(f"Session[{self._r._session_id}] failed to write cancellation termination event: {e}")
        # Batch 35: DB写入兜底,stop_session已先于cancel设置COMPLETED,
        # 此处失败仅记录debug(状态已是终态,避免二次写入竞态)
        try:
            async with self._r._uow_factory() as uow:
                await uow.session.update_status(self._r._session_id, SessionStatus.COMPLETED)
        except Exception as e:
            logger.debug(f"Session[{self._r._session_id}] fallback status update failed during cancellation (already set by stop_session): {e}")