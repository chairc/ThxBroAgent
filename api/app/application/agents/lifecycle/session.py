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

"""会话收尾 mixin：错误落库、未读清零、僵尸会话恢复、停止会话与终局通知。"""
import asyncio
import logging
from app.core.config import get_settings
from app.core.features import is_queued_execution_enabled
from app.core.timeutil import utc_now
from app.domain.agents.delivery.failure_guidance import apply_guidance
from app.domain.agents.language import pick_localized, resolve_session_working_language
from app.domain.sessions.models.event import ErrorEvent, MessageEvent
from app.domain.sessions.models.session import SessionStatus
from app.domain.ports.runtime.providers import publish_node_notify
from app.domain.ports.runtime.providers import get_redis
from typing import Optional
from app.application.agents.runtime.shared import (
    _BROWSER_CLEANUP_TIMEOUT,
)

logger = logging.getLogger(__name__)


class SessionLifecycleMixin:
    """会话收尾 mixin：错误落库、未读清零、僵尸会话恢复、停止会话与终局通知。"""

    async def _safe_update_unread_count(self, session_id: str) -> None:
        """在独立的后台任务中安全地更新未读消息计数

        该方法通过asyncio.create_task()调用，运行在一个全新的asyncio Task中，
        因此不受sse_starlette的anyio cancel scope影响，数据库操作可以正常完成。
        使用uow_factory创建全新的UoW实例，避免与被取消的上下文共享数据库连接。
        """
        try:
            uow = self._uow_factory()
            async with uow:
                await uow.session.update_unread_message_count(session_id, 0)
        except Exception as e:
            logger.warning(f"session[{session_id}] background unread message count update failed: {e}")

    async def _safe_complete_session(self, session_id: str) -> None:
        """在独立的后台任务中安全地将会话状态更新为COMPLETED

        异常发生时(如LLM调用失败、工具异常)，原任务上下文可能已被anyio cancel
        scope影响，直接在except块中执行数据库操作可能被取消。通过
        asyncio.create_task()在全新Task中执行，确保会话状态一定能更新为
        COMPLETED，避免僵尸会话永久停留在RUNNING状态。
        """
        try:
            user_id = None
            uow = self._uow_factory()
            async with uow:
                session = await uow.session.get_by_id(session_id)
                if session:
                    user_id = session.user_id
                await uow.session.update_status(session_id, SessionStatus.COMPLETED)
            logger.info(f"session[{session_id}] safely updated to COMPLETED after exception")
            # 通知前端SSE会话列表刷新(状态变更: running→completed)
            await self._notify_session_update(user_id)
        except Exception as e:
            logger.warning(f"session[{session_id}] background update to COMPLETED failed: {e}")

    async def _persist_round_error(
            self, session_id: str, error: str,
            error_code: str = "INTERNAL", retryable: bool = True,
            user_message: str = "",
            bot_reason: str = "",
            language: Optional[str] = None,
    ) -> None:
        """持久化本轮失败的ErrorEvent(后台创建/启动异常时调用)

        原实现仅收敛会话状态不落事件,用户侧表现为"发消息后无任何响应";
        落库后chat()等待循环退出时经replay_missed_events补发,重连/刷新亦可见。
        C1错误恢复: 结构化字段(error_code/retryable/user_message) + 伴随落一条
        is_final assistant摘要消息(未读计数/会话列表预览不再漏感知)。
        U1失败卡片: 开关开启时按错误码填充hint/actions(关闭时不填,前端旧渲染)。
        异常吞并仅告警: 持久化失败不阻断状态收敛(_safe_complete_session兜底)。
        """
        try:
            async with self._uow_factory() as uow:
                await uow.session.add_event(session_id, apply_guidance(ErrorEvent(
                    error=error, error_code=error_code,
                    retryable=retryable, user_message=user_message,
                ), bot_reason=bot_reason, language=language))
                # C1.4: error轮is_final摘要消息(列表预览/未读计数感知失败)
                await uow.session.add_event(session_id, MessageEvent(
                    role="assistant",
                    message=user_message or error,
                    is_final=True,
                ))
        except Exception as e:
            logger.warning(f"session[{session_id}] error persisting failure error event for this round: {e}")

    async def _notify_desktop_session_end(
            self, session_id: str, user_id: str, is_error: bool,
    ) -> None:
        """会话终局桌面通知(S2): 经本地节点桥推送到用户桌面壳

        节流: 同会话120s一次(多浏览器标签/断连重连各建消费循环会重复触发终局
        分支, SETNX去重, RS3); 无在线节点/任意异常均静默降级(增强不阻断)。
        """
        try:
            r = get_redis().client
            if not await r.set(f"notify:sent:{session_id}", "1", nx=True, ex=120):
                return  # 窗口内已通知过
            async with self._uow_factory() as uow:
                session = await uow.session.get_by_id(session_id)
            title = ((session.title if session else "") or "任务")[:20]
            if is_error:
                await publish_node_notify(
                    user_id, "task_error", title, "任务执行出现问题，点击查看并重试",
                )
            else:
                await publish_node_notify(
                    user_id, "task_done", title, "任务已完成，点击查看结果",
                )
        except Exception as e:
            logger.debug(f"session[{session_id}] terminal desktop notification degraded, ignored: {e}")

    async def _mark_skill_usage_outcome(self, session_id: str, done: bool) -> None:
        """会话终局回填技能使用记录session_done(C4效果回流, 全降级)

        多消费循环(多标签/断连重连)可能重复触发终局分支, 回填幂等
        (同值UPDATE), 无需节流。
        """
        try:
            async with self._uow_factory() as uow:
                affected = await uow.skill_usage.mark_session_outcome(session_id, done)
            if affected:
                logger.debug(f"session[{session_id}] backfilled {affected} skill usage records session_done={done}")
        except Exception as e:
            logger.debug(f"session[{session_id}] skill usage terminal backfill degraded, ignored: {e}")

    async def start_zombie_recovery(self) -> None:
        """启动僵尸会话恢复后台任务

        定时检测RUNNING/PENDING状态超时的会话(后台任务异常终止后遗留的僵尸会话),
        标记为COMPLETED并通知前端。覆盖GeneratorExit/API崩溃/OOM等导致会话状态
        未更新的场景,作为异常处理的兜底防线。

        多实例安全: 多个API副本同时运行时,各副本独立检测。update_status是幂等操作,
        重复标记COMPLETED无副作用(WAITING状态保持不变,等待用户回复)。
        """
        if self._zombie_recovery_task is not None and not self._zombie_recovery_task.done():
            logger.warning("zombie session recovery task already running, skipping duplicate start")
            return
        settings = get_settings()
        if not settings.zombie_session_recovery_enabled:
            logger.info("zombie session recovery disabled (zombie_session_recovery_enabled=false)")
            return
        self._zombie_recovery_task = asyncio.create_task(self._zombie_recovery_loop())
        logger.info(
            f"zombie session recovery started: interval={settings.zombie_session_recovery_interval}s, "
            f"stale_threshold={settings.zombie_session_stale_threshold}s"
        )

    async def stop_zombie_recovery(self) -> None:
        """停止僵尸会话恢复后台任务"""
        if self._zombie_recovery_task is not None and not self._zombie_recovery_task.done():
            self._zombie_recovery_task.cancel()
            try:
                await self._zombie_recovery_task
            except asyncio.CancelledError:
                pass
            logger.info("zombie session recovery task stopped")
        self._zombie_recovery_task = None

    async def _zombie_recovery_loop(self) -> None:
        """僵尸会话恢复周期循环(后台Task)"""
        settings = get_settings()
        interval = settings.zombie_session_recovery_interval
        stale_threshold = settings.zombie_session_stale_threshold
        # 启动后先等待一个周期,避免与lifespan其他初始化争抢资源
        await asyncio.sleep(interval)
        while True:
            try:
                await self._recover_zombie_sessions(stale_threshold)
            except asyncio.CancelledError:
                raise
            except Exception as e:
                logger.warning(f"zombie session recovery cycle execution failed (non-blocking): {e}")
            await asyncio.sleep(interval)

    async def _recover_zombie_sessions(self, stale_threshold: int) -> None:
        """检测并恢复僵尸会话(单次执行)

        检测RUNNING/PENDING状态且updated_at超过stale_threshold的会话,
        标记为COMPLETED。WAITING状态不检测(正常等待用户回复)。
        """
        stale_statuses = [SessionStatus.RUNNING, SessionStatus.PENDING]
        async with self._uow_factory() as uow:
            stale_sessions = await uow.session.get_stale_sessions(
                statuses=stale_statuses,
                older_than_seconds=stale_threshold,
            )
        if not stale_sessions:
            return
        logger.warning(
            f"detected {len(stale_sessions)} zombie sessions"
            f" (RUNNING/PENDING over {stale_threshold}s), starting recovery"
        )
        for session in stale_sessions:
            try:
                # P1修复(生产a419e1c9第三轮): 任务确已死亡的僵尸会话补写终止事件,
                # 用户刷新后可见中断原因(原仅静默置COMPLETED,前端对中断无任何感知)。
                # 区分活任务: 注册表仍可查到任务(跨副本存活,长静默但未死)时不写
                # 事件,避免对存活任务误报"异常终止"——此类由SSE侧无事件看门狗负责。
                try:
                    live_task = await self._get_task(session)
                except Exception as e:
                    logger.warning(f"zombie session[{session.id}] task liveness check failed (treating as dead): {e}")
                    live_task = None
                if live_task is None:
                    language = await resolve_session_working_language(
                        self._uow_factory, session.id,
                    )
                    asyncio.create_task(self._persist_round_error(
                        session.id,
                        pick_localized(
                            "任务执行环境异常终止,请重试",
                            "The execution environment terminated unexpectedly; please retry",
                            language,
                        ),
                        language=language,
                    ))
                asyncio.create_task(self._safe_complete_session(session.id))
                logger.info(
                    f"zombie session[{session.id}] recovery scheduled as COMPLETED"
                    f" (previous state={session.status}, since last update="
                    # updated_at为naive UTC, 必须用utc_now同基准计算, 否则东八区下恒为负/偏差8小时
                    f"{(utc_now() - session.updated_at).total_seconds():.0f}s, "
                    f"task alive={live_task is not None})"
                )
            except RuntimeError:
                logger.warning(f"zombie session[{session.id}] recovery scheduling failed (event loop may be closed)")

    async def _notify_session_update(self, user_id: Optional[str]) -> None:
        """通过Redis Pub/Sub通知前端SSE会话列表刷新

        委托统一入口notify_session_list_updated(先失效列表缓存再publish,
        保证SSE订阅者重查必读库; 历史缺陷: 此副本仅publish未失效缓存,
        消息投递后列表命中30s旧缓存导致新会话30~60s才可见)。
        AgentService在消息投递(update_latest_message)和会话完结(_safe_complete_session)时调用。
        """
        from app.domain.ports.runtime.providers import notify_session_list_updated
        await notify_session_list_updated(user_id)

    async def stop_session(self, session_id: str) -> None:
        """根据传递的会话id停止指定会话,清理浏览器状态防止续接时残留页面

        修复死锁: 原实现先获取锁再取消任务,chat持锁运行时stop等锁30s超时→静默返回→会话无法停止。
        新流程: 先置COMPLETED+取消任务(释放chat持锁),再短超时获取锁做清理;锁超时强制完结。

        流程:
        1. 查会话(无锁,读操作)
        2. 置COMPLETED(先于cancel,遵循project_memory硬约束,防止竞态)
        3. 取消任务(触发chat finally释放锁)
        4. 短超时获取锁(5s,任务已取消应快速释放)
        5. 锁成功: 清理浏览器+后台任务+注册TTL
        6. 锁失败: 仅注册TTL(沙箱有TTL兜底自动销毁,浏览器状态随沙箱销毁清空)

        Args:
            session_id: 会话 ID
        """
        # 1.查找会话(无锁,读操作不需互斥)
        async with self._uow_factory() as uow:
            session = await uow.session.get_by_id(session_id)
        if not session:
            logger.error(f"attempted to stop nonexistent session[{session_id}]")
            raise RuntimeError("任务会话不存在, 请核实后重试")

        # 2.置COMPLETED(先于cancel,遵循project_memory硬约束,防止竞态)
        # 被取消任务在CancelledError处理器中看到状态已是终态,避免二次写入
        async with self._uow_factory() as uow:
            await uow.session.update_status(session_id, SessionStatus.COMPLETED)

        # 2bis.排队执行: 停止会话时一并取消尚未开始执行的排队消息
        if self._queued_execution is not None and is_queued_execution_enabled():
            try:
                canceled = await self._queued_execution.cancel_session(session_id)
                if canceled:
                    logger.info(f"session[{session_id}] stopped; cancelled {canceled} queued messages")
            except Exception as exc:
                logger.warning(f"session[{session_id}] failed to cancel queued messages (non-blocking stop): {exc}")

        # 3.获取任务并立即取消(释放chat持有的会话锁)
        task = await self._get_task(session)
        if task:
            # 统一写停止请求标记(本副本/跨副本均写): runner取消处理器
            # _is_genuine_cancellation 依赖session级标记区分"用户停止"与
            # "内部取消泄漏"。本副本直接cancel不写标记时,用户停止会被误判为
            # 内部泄漏并下发"任务执行被异常中断"错误事件(生产8ac99cab实锤)。
            # 标记幂等,新一轮chat开始时由_remove_stop_request清除,无残留影响。
            await self._add_stop_request(session_id)
            if not task.cancel():
                # 跨副本场景: 任务在其它副本执行,本实例拿到的是只读代理无法直接取消。
                # 写入Redis停止标记(TTL=300s),由执行副本的runner在事件循环中
                # 节流检查(_check_stop_requested)感知并主动自我终止。
                logger.info(f"session[{session_id}] task running on another replica, cross-replica stop marker set")
            else:
                logger.info(f"session[{session_id}] task cancelled, waiting for session lock release")
        else:
            # task为None时,_create_task可能仍在后台shield中执行
            # 设置停止标记,后台_create_task完成后检查此标记并跳过task.invoke()
            # 写Redis跨实例共享,即便_create_task在其它API实例执行也能感知停止请求
            await self._add_stop_request(session_id)
            logger.info(f"session[{session_id}] task is None, stop marker set (task will not start after background _create_task completes)")

        # 4.尝试获取会话锁(短超时,任务已取消chat应快速释放锁)
        lock_acquired = await self._lock_session_blocking(session_id, timeout=5.0)
        if not lock_acquired:
            logger.warning(
                f"session[{session_id}] task cancelled but session lock still timed out, forcing completion (skipping browser cleanup, sandbox TTL fallback)"
            )
        try:
            # 5.清理(仅锁获取成功时执行,避免与chat竞态)
            if lock_acquired and task:
                # 清理浏览器状态(导航到空白页,释放当前页面资源)
                try:
                    await asyncio.wait_for(
                        task.cleanup_browser(),
                        timeout=_BROWSER_CLEANUP_TIMEOUT,
                    )
                    logger.info(f"session[{session_id}] browser state cleaned up before stop")
                except asyncio.TimeoutError:
                    logger.warning(f"session[{session_id}] browser cleanup before stop timed out ({_BROWSER_CLEANUP_TIMEOUT}s), does not affect main flow")
                except Exception as e:
                    logger.warning(f"session[{session_id}] failed to clean up browser before stop: {e}, does not affect main flow")

                # 取消 shell_execute(async_mode=true) 启动的后台异步任务
                try:
                    await task.cancel_background_tasks()
                    logger.info(f"session[{session_id}] cancelled background async task before stop")
                except Exception as e:
                    logger.warning(f"session[{session_id}] failed to cancel background async task before stop: {e}, does not affect main flow")

            # 6.注册沙箱延迟销毁(保留TTL时间供续接复用)
            await self._schedule_sandbox_ttl(session_id)
        finally:
            # 7.释放会话锁(仅锁获取成功时,finally确保异常路径也能释放)
            if lock_acquired:
                try:
                    await self._unlock_session(session_id)
                except Exception as e:
                    logger.warning(f"session[{session_id}] failed to release session lock after stop (non-blocking): {e}")
