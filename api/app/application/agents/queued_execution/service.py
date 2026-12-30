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

"""同会话排队执行服务(P1-3)

职责边界:
- 入队: 上限校验(仓储事务内) + 位次投影 + 指标
- 派发: DB 原子 claim 取得执行权 → 会话活跃态前置校验 → 抢会话锁 →
  会话级原子起点锁 → 标记 running → 消费本轮生成器 → 终态 + kick

正确性不依赖 Redis 会话锁: 唯一执行权由 claim_next 的原子 UPDATE 授予,
"同会话不得同时起两轮"由 mark_running 的会话级 advisory lock 兜底。
"""
import asyncio
import logging
import os
import socket
import uuid
from dataclasses import dataclass
from datetime import timedelta
from typing import TYPE_CHECKING, Optional, Set

from app.core import metrics
from app.core.timeutil import utc_now
from app.domain.sessions.models.event import ErrorEvent
from app.domain.agents.delivery.failure_guidance import apply_guidance
from app.domain.agents.language import pick_localized, resolve_session_working_language
from app.domain.sessions.models.session_queue import (
    QueuedMessage,
    QueuedMessagePayload,
    QueuedMessageStatus,
    QueueDispatchConflict,
    QueueLimitExceeded,
    conflict_backoff_seconds,
)

if TYPE_CHECKING:
    from app.application.agents.service import AgentService

logger = logging.getLogger(__name__)

_RUNNING_GRACE_SECONDS = 120
_LOCK_ACQUIRE_TIMEOUT_SECONDS = 5.0
_SWEEP_CONCURRENCY = 5


@dataclass(frozen=True)
class EnqueueResult:
    """入队结果(含用户可见位次投影)"""

    item: QueuedMessage
    position: int
    pending: int


class QueuedExecutionService:
    """排队消息的写入与后台派发"""

    def __init__(
            self,
            uow_factory,
            *,
            max_per_session: int,
            max_per_user: int,
            max_total: int,
            item_ttl_seconds: int,
            dispatch_interval_seconds: int,
            dispatch_batch: int,
            claim_lease_seconds: int,
            max_attempts: int,
            retention_days: int,
    ) -> None:
        self._uow_factory = uow_factory
        self._max_per_session = max_per_session
        self._max_per_user = max_per_user
        self._max_total = max_total
        self._item_ttl_seconds = item_ttl_seconds
        self._dispatch_interval_seconds = max(dispatch_interval_seconds, 1)
        self._dispatch_batch = max(dispatch_batch, 1)
        self._claim_lease_seconds = max(claim_lease_seconds, 1)
        self._max_attempts = max(max_attempts, 1)
        self._retention_days = max(retention_days, 1)
        self._owner = f"{socket.gethostname()}:{os.getpid()}:{uuid.uuid4().hex[:8]}"
        self._agent_provider = None
        self._inflight: Set[asyncio.Task] = set()
        self._inflight_sessions: Set[str] = set()
        # 在途期间的再次 kick 请求: 收尾时补一次, 避免丢触发也不原地自激
        self._pending_kick: Set[str] = set()
        self._loop_task: Optional[asyncio.Task] = None
        self._stopping = False

    # ------------------------------------------------------------------
    # 装配
    # ------------------------------------------------------------------
    def bind_agent_provider(self, provider) -> None:
        """注入执行入口(返回当前 AgentService 的异步可调用, 支持实例热重建)

        Args:
            provider: 提供方
        """
        self._agent_provider = provider

    @property
    def limits(self) -> dict:
        """前端展示用的上限快照(不含内部配置)"""
        return {"per_session": self._max_per_session, "per_user": self._max_per_user}

    # ------------------------------------------------------------------
    # 入队
    # ------------------------------------------------------------------
    async def enqueue(
            self, session_id: str, user_id: str, payload: QueuedMessagePayload,
    ) -> EnqueueResult:
        """入队(调用方需已确认开关开启且处于忙碌/队列非空路径)

        Args:
            session_id: 会话 ID
            user_id: 用户 ID
            payload: 载荷数据
        """
        now = utc_now()
        item = QueuedMessage(
            id=str(uuid.uuid4()),
            session_id=session_id,
            user_id=user_id,
            payload=payload,
            available_at=now,
            created_at=now,
            updated_at=now,
        )
        try:
            async with self._uow_factory() as uow:
                saved = await uow.session_queue.enqueue(
                    item,
                    max_per_session=self._max_per_session,
                    max_per_user=self._max_per_user,
                    max_total=self._max_total,
                )
            metrics.observe_queue_enqueued()
        except QueueLimitExceeded as exc:
            metrics.observe_queue_rejected(exc.dimension)
            raise
        async with self._uow_factory() as uow:
            position = await uow.session_queue.position_of(saved.id)
            pending = len(await uow.session_queue.list_queued(session_id, user_id))
        return EnqueueResult(item=saved, position=max(position, 1), pending=pending)

    async def has_pending(self, session_id: str) -> bool:
        """该会话是否还有未开始执行的排队消息(FIFO 判据)

        Args:
            session_id: 会话 ID
        """
        async with self._uow_factory() as uow:
            return await uow.session_queue.has_pending(session_id)

    # ------------------------------------------------------------------
    # 派发
    # ------------------------------------------------------------------
    def kick(self, session_id: str) -> None:
        """触发一次会话级派发(同一进程内同会话只保留一个在途任务)

        Args:
            session_id: 会话 ID
        """
        if self._stopping or self._agent_provider is None:
            return
        if session_id in self._inflight_sessions:
            self._pending_kick.add(session_id)
            return
        try:
            task = asyncio.create_task(self._dispatch_guarded(session_id))
        except RuntimeError:
            logger.warning("queue[%s] unable to create dispatch task (event loop closed)", session_id)
            return
        self._inflight.add(task)
        self._inflight_sessions.add(session_id)
        task.add_done_callback(lambda t: self._after_dispatch(session_id, t))

    def _after_dispatch(self, session_id: str, task: asyncio.Task) -> None:
        """派发任务收尾: 仅在确有推进(或期间有新触发)时继续, 否则交由扫描循环"""
        self._release_inflight(session_id)
        progressed = False
        if not task.cancelled():
            try:
                progressed = bool(task.result())
            except Exception:
                progressed = False
        if progressed or session_id in self._pending_kick:
            self._pending_kick.discard(session_id)
            self.kick(session_id)

    def _release_inflight(self, session_id: str) -> None:
        self._inflight_sessions.discard(session_id)
        self._inflight = {t for t in self._inflight if not t.done()}

    async def _dispatch_guarded(self, session_id: str) -> bool:
        try:
            if self._agent_provider is None:
                return False
            agent = await self._agent_provider()
            return await self.dispatch_session(session_id, agent)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # 后台任务不允许异常逃逸
            logger.error("queue[%s] dispatch error: %s", session_id, exc, exc_info=True)
            return False

    async def dispatch_session(self, session_id: str, agent: "AgentService") -> bool:
        """取该会话队首并在满足条件时开始一轮; 返回是否推进(执行了一轮)

        Args:
            session_id: 会话 ID
            agent: 智能体对象
        """
        # 0.前置活跃态判定: 用户轮次仍在跑时不 claim, 避免每轮扫描都刷 attempts
        async with self._uow_factory() as uow:
            session = await uow.session.get_by_id(session_id)
        if session is not None and await agent.is_round_active(session):
            return False

        async with self._uow_factory() as uow:
            item = await uow.session_queue.claim_next(
                session_id, owner=self._owner, lease_seconds=self._claim_lease_seconds,
            )
        if item is None:
            return False

        lock_acquired = False
        started = False
        try:
            # 1.会话存在性(已删除则不执行、不写事件)
            async with self._uow_factory() as uow:
                session = await uow.session.get_by_id(session_id)
            if session is None:
                await self._finish(item.id, QueuedMessageStatus.CANCELED)
                return False

            # 2.先判活跃态(锁可能已过期/被误删, 状态与任务存活才是权威)
            if await agent.is_round_active(session):
                await self._release(item.id, "session busy")
                metrics.observe_queue_claim_conflict()
                return False

            # 3.抢会话锁(限时), 保证与用户请求侧的互斥
            lock_acquired = await agent.acquire_dispatch_lock(
                session_id, timeout=_LOCK_ACQUIRE_TIMEOUT_SECONDS,
            )
            if not lock_acquired:
                await self._release(item.id, "session lock busy")
                metrics.observe_queue_claim_conflict()
                return False

            # 4.复检: 抢锁窗口内可能已有新一轮开始, 或用户已取消
            async with self._uow_factory() as uow:
                latest_item = await uow.session_queue.get_by_id(item.id)
                session = await uow.session.get_by_id(session_id)
            if latest_item is None or latest_item.status is not QueuedMessageStatus.CLAIMED:
                return False
            if session is None:
                await self._finish(item.id, QueuedMessageStatus.CANCELED)
                return False
            if await agent.is_round_active(session):
                await self._release(item.id, "session busy after lock")
                metrics.observe_queue_claim_conflict()
                return False

            # 5.原子起点: 同会话已有 running 行则拒绝(不依赖 Redis 锁)
            async with self._uow_factory() as uow:
                started = await uow.session_queue.mark_running(item.id, session_id)
            if not started:
                await self._release(item.id, "another queued turn running")
                metrics.observe_queue_claim_conflict()
                return False

            metrics.observe_queue_dispatched()
            if latest_item.created_at is not None:
                metrics.observe_queue_wait(
                    (utc_now() - latest_item.created_at).total_seconds()
                )
            logger.info(
                "queue[%s] started execution queue_id=%s attempts=%s",
                session_id, item.id, item.attempts,
            )

            # 6.执行本轮并消费完整生成器
            async for _event in agent.run_queued_turn(item):
                pass
            await self._finish(item.id, QueuedMessageStatus.DONE)
            return True
        except QueueDispatchConflict:
            metrics.observe_queue_claim_conflict()
            await self._release(item.id, "dispatch conflict")
            return False
        except asyncio.CancelledError:
            # 停机中断: 保留 running, 由"会话不活跃 + 宽限期"回收判定
            logger.warning("queue[%s] dispatch cancelled, keeping running for reclamation", session_id)
            raise
        except Exception as exc:
            logger.error("queue[%s] execution failed this round: %s", session_id, exc, exc_info=True)
            metrics.observe_queue_dispatch_failed("error")
            await self._finish(item.id, QueuedMessageStatus.FAILED, str(exc))
            return False
        finally:
            if lock_acquired:
                try:
                    await agent.release_dispatch_lock(session_id)
                except Exception as exc:
                    logger.warning("queue[%s] failed to release session lock: %s", session_id, exc)

    async def _release(self, item_id: str, error: str) -> None:
        try:
            async with self._uow_factory() as uow:
                await uow.session_queue.release_claim(
                    item_id, delay_seconds=conflict_backoff_seconds(), error=error,
                )
        except Exception as exc:
            logger.warning("queue item[%s] failed to requeue: %s", item_id, exc)

    async def _finish(
            self,
            item_id: str,
            status: QueuedMessageStatus,
            error: Optional[str] = None,
    ) -> None:
        try:
            async with self._uow_factory() as uow:
                await uow.session_queue.mark_terminal(item_id, status, error)
        except Exception as exc:
            logger.warning("queue item[%s] failed to write terminal state: %s", item_id, exc)

    # ------------------------------------------------------------------
    # 扫描循环
    # ------------------------------------------------------------------
    async def sweep_once(self) -> None:
        """一轮维护: 回收租约 → 过期 → 派发候选 → 清理 → 深度刷新"""
        await self._recover_leases()
        await self._expire_items()
        await self._dispatch_candidates()
        await self._purge_terminal()
        try:
            async with self._uow_factory() as uow:
                metrics.observe_queue_depth(await uow.session_queue.active_total())
        except Exception as exc:
            logger.debug("queue depth refresh failed: %s", exc)

    async def _recover_leases(self) -> None:
        try:
            async with self._uow_factory() as uow:
                recovered = await uow.session_queue.recover_expired_leases(
                    utc_now(),
                    max_attempts=self._max_attempts,
                    running_grace_seconds=_RUNNING_GRACE_SECONDS,
                )
        except Exception as exc:
            logger.warning("queue lease reclamation failed: %s", exc)
            return
        for item in recovered:
            metrics.observe_queue_recovered()
            if item.status is QueuedMessageStatus.QUEUED:
                self.kick(item.session_id)

    async def _expire_items(self) -> None:
        cutoff = utc_now() - timedelta(seconds=self._item_ttl_seconds)
        try:
            async with self._uow_factory() as uow:
                expired = await uow.session_queue.expire_older_than(cutoff)
        except Exception as exc:
            logger.warning("queue expiry processing failed: %s", exc)
            return
        for item in expired:
            metrics.observe_queue_expired()
            language = await resolve_session_working_language(
                self._uow_factory, item.session_id,
            )
            text = pick_localized(
                "排队消息等待超时，未执行，请重新发送",
                "The queued message timed out and was not executed; please send it again",
                language,
            )
            try:
                async with self._uow_factory() as uow:
                    await uow.session.add_event(item.session_id, apply_guidance(ErrorEvent(
                        error=text,
                        error_code="QUEUE_EXPIRED",
                        retryable=False,
                        user_message=text,
                    ), language=language))
            except Exception as exc:
                logger.warning("queue[%s] failed to write expiry event: %s", item.session_id, exc)

    async def _dispatch_candidates(self) -> None:
        if self._agent_provider is None:
            return
        try:
            async with self._uow_factory() as uow:
                session_ids = await uow.session_queue.list_dispatchable_sessions(
                    self._dispatch_batch,
                )
        except Exception as exc:
            logger.warning("queue candidate session query failed: %s", exc)
            return
        if not session_ids:
            return
        agent = await self._agent_provider()
        semaphore = asyncio.Semaphore(_SWEEP_CONCURRENCY)

        async def _run(sid: str) -> None:
            async with semaphore:
                await self.dispatch_session(sid, agent)

        await asyncio.gather(*(_run(sid) for sid in session_ids), return_exceptions=True)

    async def _purge_terminal(self) -> None:
        cutoff = utc_now() - timedelta(days=self._retention_days)
        try:
            async with self._uow_factory() as uow:
                await uow.session_queue.purge_terminal(cutoff)
        except Exception as exc:
            logger.debug("queue terminal state cleanup failed: %s", exc)

    async def _loop(self) -> None:
        logger.info("queue dispatch loop started interval=%ss owner=%s",
                    self._dispatch_interval_seconds, self._owner)
        while not self._stopping:
            try:
                await self.sweep_once()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning("queue scan round error: %s", exc)
            await asyncio.sleep(self._dispatch_interval_seconds)

    def start(self) -> None:
        """启动本进程的派发循环(调用方需已确认开关开启)"""
        if self._loop_task is not None and not self._loop_task.done():
            return
        self._stopping = False
        self._loop_task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        """停止循环并等待在途派发(≤10s); 未完成行保留 running 待回收"""
        self._stopping = True
        if self._loop_task is not None:
            self._loop_task.cancel()
            try:
                await self._loop_task
            except (asyncio.CancelledError, Exception):
                pass
            self._loop_task = None
        pending = [task for task in self._inflight if not task.done()]
        if pending:
            done, still = await asyncio.wait(pending, timeout=10)
            for task in still:
                task.cancel()
        self._inflight.clear()
        self._inflight_sessions.clear()
        self._pending_kick.clear()

    # ------------------------------------------------------------------
    # 用户可见操作
    # ------------------------------------------------------------------
    async def list_for_session(self, session_id: str, user_id: str):
        """列出指定会话的任务

        Args:
            session_id: 会话 ID
            user_id: 用户 ID
        """
        async with self._uow_factory() as uow:
            return await uow.session_queue.list_queued(session_id, user_id)

    async def cancel(self, session_id: str, user_id: str, item_id: str) -> str:
        """取消排队条目

        Args:
            session_id: 会话 ID
            user_id: 用户 ID
            item_id: 条目 ID
        """
        async with self._uow_factory() as uow:
            result = await uow.session_queue.cancel(item_id, session_id, user_id)
        if result == "canceled":
            metrics.observe_queue_canceled()
        return result

    async def cancel_session(self, session_id: str) -> int:
        """停止会话时取消其未开始执行的排队消息

        Args:
            session_id: 会话 ID
        """
        async with self._uow_factory() as uow:
            affected = await uow.session_queue.cancel_session(session_id)
        for _ in range(affected):
            metrics.observe_queue_canceled()
        return affected