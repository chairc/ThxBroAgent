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

"""A2A 入站协议编排 Mixin。

承载任务提交（校验/鉴权/限流/幂等/并发上限）、任务状态查询（凭证隔离）、
启动恢复、租约接管扫描与终态机会式清理。
"""
from __future__ import annotations

import asyncio
import logging
import secrets
import time
from datetime import timedelta
from typing import Dict, Tuple

from app.application.a2a.base import (
    A2AInboundError,
    _BACKGROUND_TASKS,
    _spawn_background,
    audit_logger,
)
from app.core.config import get_settings
from app.core.features import is_a2a_inbound_enabled
from app.core.i18n import localized
from app.core.timeutil import utc_now
from app.domain.a2a.models.a2a_inbound import (
    A2AInboundTask,
    A2AInboundTaskStatus,
)

logger = logging.getLogger(__name__)


class A2AProtocolMixin:
    """入站协议提交/查询/恢复/清理"""

    async def submit_message(
            self,
            slug: str,
            headers: Dict[str, str],
            method: str,
            path: str,
            raw_body: bytes,
            client_message_id: str,
            text: str,
            request_id: str = "",
    ) -> Tuple[A2AInboundTask, bool]:
        """提交异步任务；返回 (任务, 是否幂等重放)

        Args:
            slug: 标识
            headers: 请求头
            method: HTTP 方法
            path: 路径
            raw_body: 原始请求体
            client_message_id: 客户端消息 ID
            text: 文本内容
            request_id: 请求 ID
        """
        message_id = (client_message_id or "").strip()
        message_text = (text or "").strip()
        if not message_id or len(message_id) > 128:
            raise A2AInboundError(
                400, "A2A_MESSAGE_INVALID",
                localized("message.messageId is required and must be at most 128 characters"),
            )
        if not message_text:
            raise A2AInboundError(
                400, "A2A_MESSAGE_INVALID", localized("message must contain at least one non-empty text part"),
            )

        identity = await self._authenticate(slug, headers, method, path, raw_body)
        await self._check_rate_limit(identity.client.id)

        settings = get_settings()
        timeout_seconds = settings.a2a_inbound_task_timeout_seconds
        task_id = secrets.token_hex(16)
        now = utc_now()

        try:
            async with self._uow_factory() as uow:
                # 事务级 advisory lock：同一 Bot 的幂等检查/计数/插入串行化
                await uow.a2a_inbound.acquire_bot_lock(identity.bot.id)
                existing = await uow.a2a_inbound.get_task_by_idempotency(
                    identity.bot.id, identity.client.id, message_id,
                )
                if existing is not None:
                    audit_logger.info(
                        "bot_audit action=a2a_message_replay client=%s bot=%s "
                        "task=%s request_id=%s",
                        identity.client.id, identity.bot.id, existing.id, request_id,
                    )
                    return existing, True

                active = await uow.a2a_inbound.count_active_tasks(identity.bot.id)
                if active >= settings.a2a_inbound_max_concurrent_tasks:
                    raise A2AInboundError(
                        429, "A2A_BOT_OVERLOADED",
                        localized("This Bot has reached its concurrent task limit; retry later"),
                        retryable=True,
                    )

                task, created = await uow.a2a_inbound.insert_task({
                    "id": task_id,
                    "bot_id": identity.bot.id,
                    "bot_version_id": identity.version.id,
                    "client_id": identity.client.id,
                    "client_message_id": message_id,
                    "status": A2AInboundTaskStatus.QUEUED.value,
                    "request": {"text": message_text},
                    "timeout_seconds": timeout_seconds,
                    "created_at": now,
                })
                if not created or task is None:
                    # 唯一约束兜底命中：同一幂等键的并发赢家已插入
                    task = await uow.a2a_inbound.get_task_by_idempotency(
                        identity.bot.id, identity.client.id, message_id,
                    )
                    if task is None:
                        raise A2AInboundError(
                            409, "A2A_IDEMPOTENCY_CONFLICT",
                            localized("Idempotency key conflict; please retry"), retryable=True,
                        )
                    return task, True
        except A2AInboundError:
            raise
        except Exception as exc:
            # advisory lock 超时 / 数据库异常统一返回可重试错误
            logger.warning("inbound task submission failed bot=%s: %s", identity.bot.id, exc)
            raise A2AInboundError(
                503, "A2A_TEMPORARILY_UNAVAILABLE",
                localized("Service is busy; retry later"), retryable=True,
            ) from exc

        _spawn_background(self._execute_task(task.id))
        self._schedule_purge()
        audit_logger.info(
            "bot_audit action=a2a_message_send client=%s bot=%s task=%s "
            "message_id=%s request_id=%s",
            identity.client.id, identity.bot.id, task.id, message_id, request_id,
        )
        return task, False

    async def get_task_status(
            self,
            slug: str,
            headers: Dict[str, str],
            method: str,
            path: str,
            raw_body: bytes,
            task_id: str,
            request_id: str = "",
    ) -> A2AInboundTask:
        """轮询任务状态（只能读取本凭证创建的任务）

        Args:
            slug: 标识
            headers: 请求头
            method: HTTP 方法
            path: 路径
            raw_body: 原始请求体
            task_id: 任务 ID
            request_id: 请求 ID
        """
        identity = await self._authenticate(slug, headers, method, path, raw_body)
        async with self._uow_factory() as uow:
            task = await uow.a2a_inbound.get_task((task_id or "").strip())
        if (
                task is None
                or task.client_id != identity.client.id
                or task.bot_id != identity.bot.id
        ):
            # 不区分“不存在”和“无权查看”，避免泄露任务存在性
            raise A2AInboundError(404, "A2A_TASK_NOT_FOUND", localized("Task not found"))
        audit_logger.info(
            "bot_audit action=a2a_task_get client=%s bot=%s task=%s status=%s "
            "request_id=%s",
            identity.client.id, identity.bot.id, task.id, task.status.value,
            request_id,
        )
        return task

    # ==================== 启动恢复 / 清理 ====================

    async def startup_recovery(self) -> None:
        """进程启动恢复：只终结“真正超期”的任务，并启动租约接管扫描

        与 U5 的区别：不再把重启前遗留的 queued/running 一概置 failed。
        正在执行的任务保留租约，租约到期后任何副本都可接管；
        只有超过任务期限（created_at + timeout）的才置 timed_out。
        """
        settings = get_settings()
        now = utc_now()
        overdue_before = now - timedelta(
            seconds=settings.a2a_inbound_task_timeout_seconds,
        )
        retention_before = now - timedelta(
            days=settings.a2a_inbound_task_retention_days,
        )
        try:
            async with self._uow_factory() as uow:
                expired = await uow.a2a_inbound.expire_overdue_tasks(
                    overdue_before, now,
                    "A2A_TASK_TIMED_OUT",
                    localized("The task exceeded its execution deadline and was terminated"),
                )
                purged = await uow.a2a_inbound.purge_terminal_tasks(
                    retention_before,
                )
            self._last_purge_at = time.monotonic()
            if expired or purged:
                logger.info(
                    "A2A inbound startup recovery: overdue tasks=%s purged expired tasks=%s",
                    expired, purged,
                )
        except Exception as exc:
            logger.warning("A2A inbound startup recovery failed (non-blocking startup): %s", exc)
        finally:
            # 开关关闭时不执行任何入站任务，只保留数据清理
            if is_a2a_inbound_enabled():
                self.start_lease_reclaimer()

    def start_lease_reclaimer(self) -> None:
        """启动租约接管扫描（进程内单例，幂等）"""
        if self._reclaimer_task is not None and not self._reclaimer_task.done():
            return
        self._reclaimer_task = asyncio.create_task(self._lease_reclaimer_loop())
        _BACKGROUND_TASKS.add(self._reclaimer_task)
        self._reclaimer_task.add_done_callback(_BACKGROUND_TASKS.discard)

    async def _lease_reclaimer_loop(self) -> None:
        interval = max(2, get_settings().a2a_inbound_lease_reconcile_seconds)
        while True:
            try:
                await asyncio.sleep(interval)
                await self._reclaim_expired_once()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning("A2A inbound lease takeover scan failed: %s", exc)

    async def _reclaim_expired_once(self) -> int:
        """扫描 queued / 租约过期的 running 并尝试接管执行"""
        async with self._uow_factory() as uow:
            task_ids = await uow.a2a_inbound.list_reclaimable(utc_now())
        for task_id in task_ids:
            _spawn_background(self._execute_task(task_id))
        if task_ids:
            logger.info("A2A inbound lease scan: %s candidate tasks", len(task_ids))
        return len(task_ids)

    def _schedule_purge(self) -> None:
        """机会式清理：每进程每小时最多一次，异步执行不阻塞提交"""
        now = time.monotonic()
        if now - self._last_purge_at < 3600:
            return
        self._last_purge_at = now
        _spawn_background(self._purge_once())

    async def _purge_once(self) -> None:
        retention_before = utc_now() - timedelta(
            days=get_settings().a2a_inbound_task_retention_days,
        )
        try:
            async with self._uow_factory() as uow:
                purged = await uow.a2a_inbound.purge_terminal_tasks(
                    retention_before,
                )
            if purged:
                logger.info("A2A inbound purged expired terminal tasks: %s", purged)
        except Exception as exc:
            logger.warning("A2A inbound expired task cleanup failed: %s", exc)
