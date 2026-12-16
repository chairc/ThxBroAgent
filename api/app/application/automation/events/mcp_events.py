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

"""MCP 事件触发子域：事件分发、频控与执行分流。"""
from app.core.features import is_reply_language_enabled
from app.domain.agents.language import pick_localized, resolve_working_language
from app.domain.automation.models.automation import ExecutionStatus, ScheduledTask, TaskExecution, TaskType, TriggerType
from datetime import datetime
from typing import List, Optional
from app.application.automation.base import logger


class MCPEventMixin:
    """MCP 事件触发子域：事件分发、频控与执行分流。"""

    async def trigger_mcp_event(
        self, server_name: str, method: str, payload: dict,
    ) -> List[TaskExecution]:
        """Q4 mcp_event: MCP服务端推送通知触发的任务分发

        一次通知可能匹配多个启用任务(同一MCP服务被多任务订阅),逐任务过滤后触发:
        方法白名单 → 载荷关键词 → 静默时段 → 跨副本去重 → 同源限流 → 语义过滤 →
        例程渲染 → 直通会话/新建会话执行。单任务失败不影响其他任务,也不回抛给
        MCP连接(通知丢失由MCP服务端重发/订阅重连兜底)。

        Args:
            server_name: 服务端名称
            method: HTTP 方法
            payload: 载荷数据
        """
        if not server_name or not method:
            return []
        async with self._uow_factory() as uow:
            tasks = await uow.scheduled_task.get_enabled_by_mcp_server(server_name)

        executions: List[TaskExecution] = []
        for task in tasks:
            try:
                execution = await self._handle_mcp_event_task(task, method, payload)
            except Exception as e:
                self._count_mcp_event("error")
                logger.warning(
                    f"mcp_event task[{task.id}] processing error (isolated): {e}"
                )
                continue
            if execution is not None:
                executions.append(execution)
        return executions

    async def _handle_mcp_event_task(
        self, task: ScheduledTask, method: str, payload: dict,
    ) -> Optional[TaskExecution]:
        """处理单个mcp_event任务的事件过滤与触发(返回None表示被过滤/重复)"""
        import hashlib as _hashlib
        import json as _json
        import time as _time

        # 1.方法白名单(空=订阅该服务全部通知)
        if task.mcp_event_methods and method not in task.mcp_event_methods:
            self._count_mcp_event("method_filtered")
            return None

        # 记录类文案跟随任务指令语言(开关关闭时为None,保持中文原文)
        language = (
            resolve_working_language(task.message)
            if is_reply_language_enabled() else None
        )

        # 2.载荷关键词过滤(空=不限制;大小写不敏感)
        payload_text = _json.dumps(payload, ensure_ascii=False, sort_keys=True)
        keyword = (task.mcp_event_keyword or "").strip()
        if keyword and keyword.lower() not in payload_text.lower():
            self._count_mcp_event("keyword_filtered")
            return None

        # 3.静默时段(与webhook同口径,任务时区)
        if self._in_quiet_hours(task):
            self._count_mcp_event("quiet_hours")
            now = datetime.now()
            return TaskExecution(
                task_id=task.id, task_type=TaskType.SCHEDULED,
                task_name=task.name, user_id=task.user_id,
                trigger_type=TriggerType.MCP_EVENT,
                status=ExecutionStatus.SKIPPED,
                error=pick_localized(
                    "当前处于任务静默时段,事件未触发",
                    "The task is in its quiet hours; the event was not triggered",
                    language,
                ),
                started_at=now, finished_at=now,
            )

        # 4.跨副本去重(同一通知可能被多个持有MCP连接的副本收到):
        #   Redis SET NX固定窗口内只触发一次;Redis异常降级放行(至少一次语义)
        digest = _hashlib.sha256(
            f"{task.id}|{method}|{payload_text}".encode("utf-8")
        ).hexdigest()[:32]
        try:
            from app.domain.ports.runtime.providers import get_redis
            acquired = await get_redis().client.set(
                f"mcp_event:{task.id}:{digest}", "1", nx=True, ex=120,
            )
            if not acquired:
                self._count_mcp_event("duplicate")
                logger.info(f"mcp_event task[{task.id}] duplicate notification deduplicated: {digest}")
                return None
        except Exception as dedupe_err:
            logger.warning(f"mcp_event dedupe check error (degraded to allow): task={task.id}, err={dedupe_err}")

        # 5.同源限流(与webhook共用配置,独立key空间)
        limit = getattr(self._config, "webhook_rate_limit_per_minute", 10)
        window = getattr(self._config, "webhook_rate_limit_window_seconds", 60)
        if limit > 0:
            try:
                from app.domain.ports.runtime.providers import get_redis
                bucket = int(_time.time()) // window
                key = f"mcp_event_rl:{task.id}:{bucket}"
                count = await get_redis().client.incr(key)
                if count == 1:
                    await get_redis().client.expire(key, window)
                if count > limit:
                    self._count_mcp_event("rate_limited")
                    logger.warning(
                        f"mcp_event task[{task.id}] exceeded rate limit ({limit} times/{window}s), event skipped"
                    )
                    return None
            except Exception as rl_err:
                logger.warning(f"mcp_event rate limit check error (degraded to allow): task={task.id}, err={rl_err}")

        # 6.指令渲染(事件载荷截断防上下文膨胀)与例程填槽
        message_override = task.message
        if payload:
            message_override = (
                f"{task.message}\n\n"
                + pick_localized(
                    f"[MCP事件触发数据: {method}]",
                    f"[MCP event data: {method}]",
                    language,
                )
                + f"\n{payload_text[:2000]}"
            )
        if task.routine_id:
            rendered = await self._render_routine_for_webhook(task.routine_id, payload)
            if rendered:
                message_override = rendered

        # 7.二级语义过滤(与webhook共用开关,默认关闭;LLM异常fail-open)
        if (
            getattr(self._config, "webhook_semantic_filter_enabled", False)
            and getattr(self, "_semantic_filter", None) is not None
            and payload
        ):
            should_act, reason = await self._semantic_filter.should_act(
                task_name=task.name, task_message=task.message,
                payload_text=payload_text[:2000],
            )
            if not should_act:
                self._count_mcp_event("filtered")
                logger.info(f"mcp_event task[{task.id}] event skipped by semantic filter: {reason}")
                now = datetime.now()
                return TaskExecution(
                    task_id=task.id, task_type=TaskType.SCHEDULED,
                    task_name=task.name, user_id=task.user_id,
                    trigger_type=TriggerType.MCP_EVENT,
                    status=ExecutionStatus.SKIPPED,
                    error=pick_localized(
                        f"事件被语义过滤判定无需行动: {reason}",
                        f"The semantic filter determined no action is needed: {reason}",
                        language,
                    ),
                    started_at=now, finished_at=now,
                )

        # 8.事件直通: 配置了直通会话时注入既有会话(归属校验失败降级新建会话)
        direct_session_id = (task.webhook_direct_session_id or "").strip()
        if direct_session_id:
            injected = await self._try_direct_session_inject(
                task, direct_session_id, message_override,
            )
            if injected is not None:
                self._count_mcp_event("verified")
                return injected
            logger.warning(
                f"mcp_event task[{task.id}] direct session[{direct_session_id}] injection failed, degraded to creating new session"
            )

        execution = await self._executor.trigger(
            task_type=TaskType.SCHEDULED,
            task_id=task.id,
            trigger_type=TriggerType.MCP_EVENT,
            message_override=message_override,
        )
        self._count_mcp_event("verified")
        logger.info(f"mcp_event triggered task[{task.id}] succeeded: execution={execution.id}")
        return execution

    @staticmethod
    def _count_mcp_event(result: str) -> None:
        """记录MCP事件处理结果指标(指标异常静默)"""
        try:
            from app.core.metrics import AUTOMATION_MCP_EVENTS
            AUTOMATION_MCP_EVENTS.labels(result=result).inc()
        except Exception as e:
            logger.debug(f"failed to record MCP event metrics (ignored): {e}")
