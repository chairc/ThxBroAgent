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

"""事件触发共享辅助：静默时段、直投会话与例程渲染。"""
from app.core.features import is_reply_language_enabled
from app.domain.agents.language import pick_localized, resolve_working_language
from app.domain.automation.models.automation import ExecutionStatus, ScheduledTask, TaskExecution, TaskType, TriggerType
from datetime import datetime
from typing import Optional
from app.application.automation.base import logger


class EventDispatchMixin:
    """事件触发共享辅助：静默时段、直投会话与例程渲染。"""

    async def _try_direct_session_inject(
            self,
            task: ScheduledTask,
            session_id: str,
            message: str,
    ) -> Optional[TaskExecution]:
        """Q4-B3: webhook事件直通注入既有会话(归属校验+后台派发)

        直通语义: 事件消息作为新轮次注入目标会话(复用chat管道: 锁/持久化/
        未读数全兼容);注入后台执行(会话忙碌时内部退避重试,不阻塞webhook响应),
        执行记录代表"事件已受理派发"(SUCCESS,session_id=直通会话),轮次过程
        在会话内呈现。归属校验失败返回None由调用方降级新建会话管道。

        Returns:
            已受理派发返回TaskExecution(session_id=直通会话);校验失败返回None
        """
        from app.domain.sessions.models.session import SessionStatus
        from app.application.sessions.wake.service import spawn_wake_task

        try:
            async with self._uow_factory() as uow:
                session = await uow.session.get_by_id(session_id)
            if session is None or session.user_id != task.user_id:
                logger.warning(
                    f"webhook task[{task.id}] direct session[{session_id}] not found or not an owned session"
                )
                return None

            wake_service = await self._session_wake_service_provider()
            # 注入消息跟随任务指令语言(开关关闭时为None,保持中文原文)
            language = (
                resolve_working_language(task.message)
                if is_reply_language_enabled() else None
            )
            inject_message = pick_localized(
                f"[webhook事件直通] 任务[{task.name}]收到外部触发事件:\n{message}",
                f"[webhook event passthrough] Task [{task.name}] received an external "
                f"trigger event:\n{message}",
                language,
            )
            # 后台派发(会话忙碌时内部退避重试): 外部调用方不等待注入完成
            spawn_wake_task(wake_service.inject_session_message(
                session_id,
                inject_message,
                # 状态放宽: WAITING(挂起/追问等待)/COMPLETED(开新一轮)/PENDING均可注入
                allowed_statuses=(
                    SessionStatus.WAITING, SessionStatus.COMPLETED, SessionStatus.PENDING,
                ),
            ))

            execution = TaskExecution(
                task_id=task.id,
                task_type=TaskType.SCHEDULED,
                task_name=task.name,
                user_id=task.user_id,
                session_id=session_id,
                trigger_type=TriggerType.WEBHOOK,
                status=ExecutionStatus.SUCCESS,
                message_snapshot=message,
                error=None,
                started_at=datetime.now(),
                finished_at=datetime.now(),
            )
            async with self._uow_factory() as uow:
                await uow.task_execution.save(execution)
            logger.info(
                f"webhook task[{task.id}] event accepted, direct to session[{session_id}]: "
                f"execution={execution.id}"
            )
            return execution
        except Exception as e:
            logger.error(f"webhook task[{task.id}] direct injection error (degraded to creating new session): {e}", exc_info=True)
            return None

    async def _render_routine_for_webhook(
            self, routine_id: str, payload: Optional[dict],
    ) -> Optional[str]:
        """Q5: webhook触发的例程模板渲染(payload顶层标量键值作为槽位上下文)"""
        try:
            context = {
                str(k): str(v)
                for k, v in (payload or {}).items()
                if isinstance(v, (str, int, float, bool))
            }
            service = await self._routine_service_provider()
            return await service.render_for_trigger(routine_id, context)
        except Exception as e:
            logger.warning(f"routine[{routine_id}] webhook rendering error (falling back to static instruction): {e}")
            return None

    @staticmethod
    def _in_quiet_hours(task: ScheduledTask) -> bool:
        """判定当前是否处于任务静默时段(HH:MM,支持跨零点;解析失败fail-open)"""
        from zoneinfo import ZoneInfo

        start = (task.quiet_hours_start or "").strip()
        end = (task.quiet_hours_end or "").strip()
        if not start or not end:
            return False
        try:
            start_t = datetime.strptime(start, "%H:%M").time()
            end_t = datetime.strptime(end, "%H:%M").time()
        except ValueError:
            logger.warning(f"task[{task.id}] silent period format invalid (ignored): {start}-{end}")
            return False
        try:
            now_t = datetime.now(ZoneInfo(task.timezone or "Asia/Shanghai")).time()
        except Exception:
            now_t = datetime.now().time()
        if start_t <= end_t:
            return start_t <= now_t < end_t
        # 跨零点窗口,如 22:00-06:00
        return now_t >= start_t or now_t < end_t
