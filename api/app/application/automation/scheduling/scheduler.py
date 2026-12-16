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

"""定时任务调度器: APScheduler AsyncIOScheduler 封装。

核心机制(§2.3):
- DB为唯一事实源, MemoryJobStore不落库, 启动时从DB reconcile全部enabled任务
- job_id规约: scheduled_task:{task_id}
- job func: TaskScheduler._run_scheduled → TaskExecutor.execute_scheduled
- Trigger换算: once→DateTrigger / daily/weekly/monthly/cron→CronTrigger
- 可靠性: misfire_grace_time=300, coalesce=True, max_instances=1
- next_run_at冗余: job变更后读job.next_run_time, 转任务时区后去tzinfo落库(naive, §2.6-1)
- 优雅关闭: shutdown(wait=False), 不打断在跑执行

多副本一致性:
- 每个副本保留本地内存调度器,任务变更通过 Redis Pub/Sub(TaskChangeBus)广播到所有副本;
- 每60s全量对账一次,修复事件丢失/订阅重连期间的排程漂移;
- TaskExecutor通过DB原子认领+执行租约确保同一任务仅一个副本执行。
"""
import asyncio
import logging
from contextlib import suppress
from datetime import datetime
from typing import Callable, Optional

import pytz
from apscheduler.jobstores.memory import MemoryJobStore
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.date import DateTrigger

from app.application.automation.constants import _EVENT_SCHEDULE_TYPES
from app.application.automation.scheduling.executor import TaskExecutor
from app.application.automation.scheduling.triggers import build_time_trigger
from app.application.errors.exceptions import ValidationError
from app.domain.ports.task.change_bus import TaskChangeBus, TaskChangeEvent
from app.domain.app_config.models.app_config import AutomationConfig
from app.domain.automation.models.automation import ScheduledTask, ScheduleType
from app.domain.ports.storage.uow import IUnitOfWork

logger = logging.getLogger(__name__)

# job_id前缀: scheduled_task:{task_id}
_JOB_ID_PREFIX = "scheduled_task:"
# 全量对账间隔(秒): 兜底Pub/Sub丢事件/重连期间漏掉的变更
_RECONCILE_INTERVAL_SECONDS = 60


class TaskScheduler:
    """定时任务调度器(进程级单例)"""

    def __init__(
            self,
            uow_factory: Callable[[], IUnitOfWork],
            executor: TaskExecutor,
            config: AutomationConfig,
            change_bus: Optional[TaskChangeBus] = None,
    ) -> None:
        self._uow_factory = uow_factory
        self._executor = executor
        self._config = config
        self._change_bus = change_bus
        self._scheduler: Optional[AsyncIOScheduler] = None
        self._listener_task: Optional[asyncio.Task] = None
        self._reconcile_task: Optional[asyncio.Task] = None

    @property
    def is_running(self) -> bool:
        """调度器是否已启动"""
        return self._scheduler is not None and self._scheduler.running

    def _make_job_id(self, task_id: str) -> str:
        """构建job_id"""
        return f"{_JOB_ID_PREFIX}{task_id}"

    def _get_timezone(self, task: ScheduledTask):
        """获取任务时区对象(任务级timezone覆盖默认)"""
        try:
            return pytz.timezone(task.timezone or self._config.timezone)
        except pytz.UnknownTimeZoneError:
            logger.warning(f"task[{task.id}] timezone[{task.timezone}] invalid, falling back to default timezone")
            return pytz.timezone(self._config.timezone)

    def _to_naive_local(self, aware_dt: Optional[datetime], task: ScheduledTask) -> Optional[datetime]:
        """aware datetime转naive(任务时区的本地时间, §2.6-1落库红线)

        APScheduler的job.next_run_time为UTC aware, 需转任务时区后去tzinfo。
        """
        if aware_dt is None:
            return None
        tz = self._get_timezone(task)
        local_dt = aware_dt.astimezone(tz)
        return local_dt.replace(tzinfo=None)

    async def start(self) -> None:
        """启动调度器并从DB reconcile全部enabled任务

        启动失败仅降级记录日志, 不阻断应用(§2.6-4)。
        """
        if not self._config.enabled:
            logger.info("automation task scheduler not enabled (config enabled=false), skipping startup")
            return

        try:
            self._scheduler = AsyncIOScheduler(
                jobstores={"default": MemoryJobStore()},
                timezone=pytz.timezone(self._config.timezone),
            )
            self._scheduler.start()
            logger.info("scheduled task scheduler started")
            await self._reconcile()
            # 清理租约已过期的孤儿running执行记录(§2.6-5)
            # 仅回收租约过期记录,不会误伤其他副本仍在心跳的活跃任务
            await self._executor.reconcile_orphaned_executions()
            # 跨副本一致性: 订阅任务变更事件 + 周期全量对账
            self._start_consistency_tasks()
        except Exception as e:
            logger.error(f"scheduled task scheduler start failed (does not affect main flow): {e}", exc_info=True)
            self._scheduler = None

    def _start_consistency_tasks(self) -> None:
        """启动变更事件监听与周期对账任务(幂等)"""
        if self._listener_task is None or self._listener_task.done():
            self._listener_task = asyncio.create_task(self._listen_changes())
        if self._reconcile_task is None or self._reconcile_task.done():
            self._reconcile_task = asyncio.create_task(self._periodic_reconcile())

    async def _listen_changes(self) -> None:
        """监听其他副本发布的任务变更事件并按DB最新状态重排本副本job"""
        if self._change_bus is None:
            return
        try:
            async for event in self._change_bus.subscribe():
                await self._apply_change(event)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            logger.error(f"task change event listener exited abnormally: {e}", exc_info=True)

    async def _periodic_reconcile(self) -> None:
        """周期全量对账: 修复Pub/Sub丢事件/重连窗口的排程漂移,并回收过期租约"""
        while True:
            try:
                await asyncio.sleep(_RECONCILE_INTERVAL_SECONDS)
                await self._reconcile()
                await self._executor.reconcile_orphaned_executions()
            except asyncio.CancelledError:
                raise
            except Exception as e:
                logger.warning(f"scheduler periodic reconcile failed (retry next round): {e}")

    async def notify_task_changed(self, task_id: str, action: str = "upsert") -> None:
        """广播任务变更事件(供CRUD/启停后调用,失败由周期对账兜底)

        Args:
            task_id: 任务 ID
            action: 操作类型
        """
        if self._change_bus is None:
            return
        await self._change_bus.publish(TaskChangeEvent(task_id=task_id, action=action))

    async def _apply_change(self, event: TaskChangeEvent) -> None:
        """应用单条变更事件(以DB最新状态为准,避免删除/启用事件乱序导致误移除)"""
        if self._scheduler is None:
            return
        try:
            async with self._uow_factory() as uow:
                task = await uow.scheduled_task.get_by_id(event.task_id)
        except Exception as e:
            logger.warning(f"task[{event.task_id}] change event handling failed (next reconcile fallback): {e}")
            return
        if task is None:
            await self.remove_job_for_task(event.task_id)
        else:
            await self.reschedule_job_for_task(task)

    async def _reconcile(self) -> None:
        """以数据库为准，修复丢失的通知、旧排程和下次时间漂移"""
        if not self.is_running:
            return
        try:
            async with self._uow_factory() as uow:
                tasks = await uow.scheduled_task.get_all_enabled()
            expected_ids = {self._make_job_id(task.id) for task in tasks}
            for job in self._scheduler.get_jobs():
                if job.id.startswith(_JOB_ID_PREFIX) and job.id not in expected_ids:
                    self._scheduler.remove_job(job.id)
            for task in tasks:
                await self.reschedule_job_for_task(task)
        except Exception:
            logger.exception("scheduler reconcile failed")

    @staticmethod
    def _schedule_key(task: ScheduledTask) -> tuple:
        """仅比较触发规则，普通内容编辑不重置计时器"""
        return (
            task.schedule_type, task.timezone, task.run_at, task.time_of_day,
            tuple(task.weekdays), task.day_of_month, task.cron_expression,
        )

    async def _run_scheduled(self, task_id: str, schedule_key: tuple) -> None:
        """先释放认领事务，再执行耗时操作"""
        task = await self._claim_schedule(task_id, schedule_key)
        if task is not None:
            await self._executor.execute_scheduled(task)

    async def _claim_schedule(self, task_id: str, schedule_key: tuple) -> Optional[ScheduledTask]:
        """在同一行锁下检查旧回调并消费一次性排程"""
        async with self._uow_factory() as uow:
            task = await uow.scheduled_task.get_by_id(task_id, for_update=True)
            if not task or not task.enabled or task.schedule_type in _EVENT_SCHEDULE_TYPES:
                return None
            if self._schedule_key(task) != schedule_key:
                return None
            if task.schedule_type == ScheduleType.ONCE:
                task.enabled = False
                task.next_run_at = None
                await uow.scheduled_task.save(task)
                # 必须确认消费已提交，提交异常不能继续派发。
                await uow.commit()
            elif self.is_running:
                job = self._scheduler.get_job(self._make_job_id(task.id))
                if job and job.args[1] == schedule_key:
                    next_run = self._to_naive_local(job.next_run_time, task)
                    if task.next_run_at != next_run:
                        await uow.scheduled_task.update_next_run_at(task.id, next_run)
        return task

    async def add_job_for_task(self, task: ScheduledTask) -> None:
        """注册新任务，沿用与排程变更相同的检查"""
        await self.reschedule_job_for_task(task)

    async def remove_job_for_task(self, task_id: str) -> None:
        """移除任务job(停用/删除后调用, job不存在静默忽略)

        Args:
            task_id: 任务 ID
        """
        if not self.is_running:
            return
        try:
            self._scheduler.remove_job(self._make_job_id(task_id))
        except Exception:
            pass  # job不存在静默忽略

    async def reschedule_job_for_task(self, task: ScheduledTask) -> None:
        """重排任务job(更新调度策略后调用)

        Args:
            task: 任务对象
        """
        if not task.enabled or task.schedule_type in _EVENT_SCHEDULE_TYPES:
            await self.remove_job_for_task(task.id)
            await self._sync_next_run_at(task, None)
            return
        if not self.is_running:
            return
        job_id = self._make_job_id(task.id)
        job = self._scheduler.get_job(job_id)
        key = self._schedule_key(task)
        if job is None or job.args[1] != key:
            try:
                trigger = build_time_trigger(task, self._get_timezone(task))
            except ValidationError as exc:
                logger.error("task[%s] invalid trigger: %s", task.id, exc)
                await self.remove_job_for_task(task.id)
                await self._sync_next_run_at(task, None)
                return
            if isinstance(trigger, DateTrigger):
                delay = datetime.now(trigger.run_date.tzinfo) - trigger.run_date
                if delay.total_seconds() > self._config.misfire_grace_seconds:
                    # 超过原漏跑宽限的计划只关闭，不能在每次对账时重新提交。
                    await self.remove_job_for_task(task.id)
                    await self._claim_schedule(task.id, key)
                    return
            try:
                job = self._scheduler.add_job(
                    func=self._run_scheduled, trigger=trigger, args=[task.id, key],
                    id=job_id, replace_existing=True,
                    misfire_grace_time=self._config.misfire_grace_seconds,
                    coalesce=True, max_instances=1,
                )
            except Exception:
                logger.exception("task[%s] failed to register job", task.id)
                await self.remove_job_for_task(task.id)
                await self._sync_next_run_at(task, None)
                return
        await self._sync_next_run_at(task, self._to_naive_local(job.next_run_time, task))

    async def _sync_next_run_at(self, task: ScheduledTask, next_run: Optional[datetime]) -> None:
        """对账仅修正漂移，防止并发旧通知覆盖新排程或重新写入已消费的时间"""
        if task.next_run_at == next_run:
            return
        try:
            async with self._uow_factory() as uow:
                current = await uow.scheduled_task.get_by_id(task.id, for_update=True)
                if not current or current.enabled != task.enabled:
                    return
                if self._schedule_key(current) != self._schedule_key(task):
                    return
                if current.next_run_at == task.next_run_at:
                    await uow.scheduled_task.update_next_run_at(task.id, next_run)
                    task.next_run_at = next_run
        except Exception:
            logger.exception("task[%s] failed to sync next_run_at", task.id)

    async def shutdown(self) -> None:
        """优雅关闭调度器(wait=False不打断在跑执行)"""
        for task in (self._listener_task, self._reconcile_task):
            if task is not None and not task.done():
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task
        self._listener_task = None
        self._reconcile_task = None
        if self._scheduler is not None and self._scheduler.running:
            try:
                self._scheduler.shutdown(wait=False)
                logger.info("scheduled task scheduler stopped")
            except Exception as e:
                logger.warning(f"scheduler shutdown error (non-blocking): {e}")
        self._scheduler = None