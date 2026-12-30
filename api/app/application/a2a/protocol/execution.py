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

"""A2A 入站任务执行 Mixin。

承载租约领取与接管、心跳续租、建会话消费 chat、超时/失租/异常处理与
条件落终态，保持原租约语义与失败回执字段。
"""
from __future__ import annotations

import asyncio
import logging
from contextlib import suppress
from datetime import timedelta
from typing import Optional, Tuple

from app.application.a2a.base import (
    _PINNABLE_VERSION_STATUS,
    audit_logger,
)
from app.core.config import get_settings
from app.core.i18n import localized
from app.core.metrics import observe_a2a_lease_event
from app.core.timeutil import utc_now
from app.domain.a2a.models.a2a_inbound import (
    A2AInboundTask,
    A2AInboundTaskStatus,
)
from app.domain.bots.models.bot import (
    BotDescriptor,
    BotStatus,
    BotVersionSnapshot,
)
from app.domain.bots.models.bot_runtime import BotRuntimeProfile
from app.domain.sessions.models.event import ErrorEvent, MessageEvent

logger = logging.getLogger(__name__)


class A2AExecutionMixin:
    """入站任务后台执行与状态落库"""

    async def _execute_task(self, task_id: str) -> None:
        """后台执行：租约领取 → 建会话 → 消费 chat（心跳续租）→ 条件落终态

        租约语义（U6）：
        - 领取是一条条件 UPDATE，queued 可领，running 仅租约过期可接管；
        - 执行期间心跳续租，续租失败说明执行权已被其他副本拿走，立即停止会话，
          不写终态（由新持有者写）；
        - `finish_task` 带 `claimed_by` 条件，旧执行者无法覆盖接管者的结果；
        - 任务期限从 `created_at` 起算，接管不会重置，超期一律 timed_out。
        """
        task = await self._load_task(task_id)
        if task is None or task.is_terminal:
            return

        settings = get_settings()
        lease_seconds = max(5, settings.a2a_inbound_lease_seconds)
        previous_owner = task.claimed_by
        previous_status = task.status
        claimed = await self._claim(task_id, lease_seconds)
        if claimed is None:
            # 已被其他执行者有效持有或已终态：绝不重复执行
            return
        if (
                previous_status is A2AInboundTaskStatus.RUNNING
                and previous_owner
                and previous_owner != self._worker_id
        ):
            observe_a2a_lease_event("taken_over")
            logger.warning(
                "A2A inbound task[%s] lease expired and taken over: %s -> %s",
                task_id, previous_owner, self._worker_id,
            )
        else:
            observe_a2a_lease_event("claimed")

        deadline = (claimed.created_at or utc_now()) + timedelta(
            seconds=claimed.timeout_seconds,
        )
        remaining = (deadline - utc_now()).total_seconds()
        if remaining <= 0:
            await self._finish(
                task_id, A2AInboundTaskStatus.TIMED_OUT,
                error_code="A2A_TASK_TIMED_OUT",
                error_message=localized("The task exceeded its execution deadline and was not started"),
                claimed_by=self._worker_id,
            )
            observe_a2a_lease_event("timed_out")
            return

        bot, version = await self._load_run_target(claimed)
        if bot is None or version is None:
            await self._finish(
                task_id, A2AInboundTaskStatus.FAILED,
                error_code="A2A_BOT_UNAVAILABLE",
                error_message=localized("The Bot is disabled or its version was revoked; the task was not started"),
                claimed_by=self._worker_id,
            )
            return

        # 接管场景：上一次中断留下的会话先停掉，避免僵尸会话继续写事件
        if claimed.session_id:
            await self._stop_session(claimed.session_id)

        session_id = ""
        lease_lost = asyncio.Event()
        heartbeat_task = asyncio.create_task(
            self._heartbeat_loop(task_id, lease_seconds, lease_lost),
        )
        consume_task: Optional[asyncio.Task] = None
        lost_task: Optional[asyncio.Task] = None
        try:
            session = await self._session_service.create_session(
                user_id=None,
                title=f"[A2A] {bot.name}",
                bot_id=bot.id,
                bot_version_id=version.id,
                bot_mode="single",
                origin="inbound",
            )
            session_id = session.id
            await self._set_session(task_id, session_id)

            text = (claimed.request or {}).get("text", "")
            consume_task = asyncio.create_task(
                self._consume_chat(session_id, text),
            )
            lost_task = asyncio.create_task(lease_lost.wait())
            done, _ = await asyncio.wait(
                {consume_task, lost_task},
                timeout=max(1.0, remaining),
                return_when=asyncio.FIRST_COMPLETED,
            )

            if not done:
                # 到达任务期限：停止会话并落 timed_out
                consume_task.cancel()
                with suppress(asyncio.CancelledError, Exception):
                    await consume_task
                await self._stop_session(session_id)
                await self._finish(
                    task_id, A2AInboundTaskStatus.TIMED_OUT,
                    error_code="A2A_TASK_TIMED_OUT",
                    error_message=localized("Task execution timed out and was stopped"),
                    claimed_by=self._worker_id,
                )
                observe_a2a_lease_event("timed_out")
                audit_logger.info(
                    "bot_audit action=a2a_task_timeout bot=%s task=%s",
                    claimed.bot_id, task_id,
                )
                return

            if consume_task not in done or consume_task.cancelled():
                # 租约易主：立即停止旧会话，终态由新持有者负责
                if not consume_task.done():
                    consume_task.cancel()
                with suppress(asyncio.CancelledError, Exception):
                    await consume_task
                await self._stop_session(session_id)
                observe_a2a_lease_event("lost")
                logger.warning(
                    "A2A inbound task[%s] lease lost, stopping execution on this instance", task_id,
                )
                return

            result_text, error = consume_task.result()
        except asyncio.CancelledError:
            await self._stop_session(session_id)
            raise
        except Exception as exc:
            logger.exception("inbound task[%s] execution error", task_id)
            await self._stop_session(session_id)
            await self._finish(
                task_id, A2AInboundTaskStatus.FAILED,
                error_code="A2A_TASK_FAILED",
                error_message=localized("Task execution failed: {error}", error=exc),
                claimed_by=self._worker_id,
            )
            return
        finally:
            for pending in (heartbeat_task, lost_task, consume_task):
                if pending is not None and not pending.done():
                    pending.cancel()
                    with suppress(asyncio.CancelledError, Exception):
                        await pending

        if error:
            finished = await self._finish(
                task_id, A2AInboundTaskStatus.FAILED,
                error_code="A2A_TASK_FAILED", error_message=error,
                claimed_by=self._worker_id,
            )
        else:
            finished = await self._finish(
                task_id, A2AInboundTaskStatus.COMPLETED,
                result_text=result_text or "",
                claimed_by=self._worker_id,
            )
        if not finished:
            logger.warning(
                "A2A inbound task[%s] terminal state write failed (lease transferred or already terminal)", task_id,
            )
            return
        audit_logger.info(
            "bot_audit action=a2a_task_finish bot=%s task=%s status=%s",
            claimed.bot_id, task_id,
            "failed" if error else "completed",
        )

    async def _heartbeat_loop(
            self,
            task_id: str,
            lease_seconds: int,
            lease_lost: asyncio.Event,
    ) -> None:
        """执行期心跳续租；续租失败即认定执行权丢失"""
        interval = max(1.0, lease_seconds / 3.0)
        try:
            while True:
                await asyncio.sleep(interval)
                if not await self._renew_lease(task_id, lease_seconds):
                    lease_lost.set()
                    return
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("A2A inbound task[%s] lease renewal error: %s", task_id, exc)
            lease_lost.set()

    async def _consume_chat(
            self,
            session_id: str,
            text: str,
    ) -> Tuple[str, str]:
        """消费 chat 生成器至终态，返回 (最终消息, 错误信息)"""
        final_message = ""
        async for event in self._agent_service.chat(
                session_id=session_id, message=text,
        ):
            if isinstance(event, MessageEvent) and getattr(event, "is_final", False):
                final_message = event.message or ""
            elif isinstance(event, ErrorEvent):
                return final_message, event.error or localized("Agent execution failed")
        if not final_message:
            return "", localized("The Bot produced no final message")
        return final_message, ""

    async def _stop_session(self, session_id: str) -> None:
        if not session_id:
            return
        try:
            await self._agent_service.stop_session(session_id)
        except Exception as exc:
            logger.warning("inbound task failed to stop session[%s]: %s", session_id, exc)

    # ==================== 内部：数据访问 ====================

    async def _load_task(self, task_id: str) -> Optional[A2AInboundTask]:
        async with self._uow_factory() as uow:
            return await uow.a2a_inbound.get_task(task_id)

    async def _claim(
            self,
            task_id: str,
            lease_seconds: int,
    ) -> Optional[A2AInboundTask]:
        now = utc_now()
        async with self._uow_factory() as uow:
            return await uow.a2a_inbound.claim_task(
                task_id,
                self._worker_id,
                now,
                now + timedelta(seconds=lease_seconds),
            )

    async def _renew_lease(self, task_id: str, lease_seconds: int) -> bool:
        async with self._uow_factory() as uow:
            return await uow.a2a_inbound.renew_lease(
                task_id,
                self._worker_id,
                utc_now() + timedelta(seconds=lease_seconds),
            )

    async def _finish(
            self,
            task_id: str,
            status: A2AInboundTaskStatus,
            result_text: Optional[str] = None,
            error_code: Optional[str] = None,
            error_message: Optional[str] = None,
            from_statuses=("running",),
            claimed_by: Optional[str] = None,
    ) -> bool:
        async with self._uow_factory() as uow:
            return await uow.a2a_inbound.finish_task(
                task_id, status.value, utc_now(),
                result_text=result_text,
                error_code=error_code,
                error_message=error_message,
                from_statuses=from_statuses,
                claimed_by=claimed_by,
            )

    async def _set_session(self, task_id: str, session_id: str) -> None:
        async with self._uow_factory() as uow:
            await uow.a2a_inbound.set_task_session(task_id, session_id)

    async def _load_run_target(
            self,
            task: A2AInboundTask,
    ) -> Tuple[Optional[BotDescriptor], Optional[BotVersionSnapshot]]:
        """执行前复核：Bot 仍启用且固定版本仍发布"""
        async with self._uow_factory() as uow:
            bot = await uow.bot.get_any(task.bot_id)
            if bot is None or bot.status is not BotStatus.ACTIVE:
                return None, None
            if not task.bot_version_id:
                return None, None
            version = await uow.bot.get_version(task.bot_version_id)
            if (
                    version is None
                    or version.bot_id != bot.id
                    or version.status != _PINNABLE_VERSION_STATUS
            ):
                return None, None
            try:
                BotRuntimeProfile.from_records(bot, version)
            except ValueError:
                return None, None
        return bot, version
