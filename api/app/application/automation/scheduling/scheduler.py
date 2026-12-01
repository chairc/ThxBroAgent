#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""定时任务调度器: APScheduler AsyncIOScheduler 封装。

核心机制(§2.3):
- DB为唯一事实源, MemoryJobStore不落库, 启动时从DB reconcile全部enabled任务
- job_id规约: scheduled_task:{task_id}
- job func: TaskExecutor.execute_scheduled(task_id)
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
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.date import DateTrigger

from app.application.automation.scheduling.executor import TaskExecutor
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

    def _build_trigger(self, task: ScheduledTask):
        """根据调度策略构建APScheduler Trigger

        Returns:
            APScheduler Trigger对象, 构建失败返回None(调用方跳过该任务)
        """
        tz = self._get_timezone(task)
        try:
            if task.schedule_type == ScheduleType.ONCE:
                if not task.run_at:
                    logger.warning(f"task[{task.id}] once type missing run_at, skipped")
                    return None
                # run_at为naive, 需localize为aware
                run_date = tz.localize(task.run_at)
                return DateTrigger(run_date=run_date, timezone=tz)

            # 解析HH:MM
            hour, minute = self._parse_time_of_day(task.time_of_day)

            if task.schedule_type == ScheduleType.DAILY:
                return CronTrigger(hour=hour, minute=minute, timezone=tz)

            if task.schedule_type == ScheduleType.WEEKLY:
                if not task.weekdays:
                    logger.warning(f"task[{task.id}] weekly type missing weekdays, skipped")
                    return None
                # weekdays: 0=周一…6=周日, APScheduler day_of_week 0-6 周一-周日
                dow = ",".join(str(w) for w in task.weekdays)
                return CronTrigger(day_of_week=dow, hour=hour, minute=minute, timezone=tz)

            if task.schedule_type == ScheduleType.MONTHLY:
                if not task.day_of_month:
                    logger.warning(f"task[{task.id}] monthly type missing day_of_month, skipped")
                    return None
                return CronTrigger(day=task.day_of_month, hour=hour, minute=minute, timezone=tz)

            if task.schedule_type == ScheduleType.CRON:
                if not task.cron_expression:
                    logger.warning(f"task[{task.id}] cron type missing cron_expression, skipped")
                    return None
                return CronTrigger.from_crontab(task.cron_expression, timezone=tz)

            logger.warning(f"task[{task.id}] unknown schedule type[{task.schedule_type}], skipped")
            return None
        except Exception as e:
            logger.error(f"task[{task.id}] Trigger build failed: {e}")
            return None

    @staticmethod
    def _parse_time_of_day(time_of_day: str) -> tuple:
        """解析HH:MM格式时间, 返回(hour, minute)"""
        try:
            parts = (time_of_day or "09:00").split(":")
            return int(parts[0]), int(parts[1])
        except (ValueError, IndexError):
            logger.warning(f"time format[{time_of_day}] invalid, falling back to 09:00")
            return 9, 0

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
        # 无论事件是delete还是upsert,均以DB当前状态决定注册/移除:
        # 若删除事件晚于重新启用事件到达,任务仍enabled则保持调度,不会被临时移除。
        if task is None or not task.enabled:
            await self.remove_job_for_task(event.task_id)
            await self._update_next_run_at_in_db(event.task_id, None)
            return
        if self._add_job_internal(task):
            await self._sync_next_run_at(task)

    async def _reconcile(self) -> None:
        """从DB加载全部enabled任务并注册job,同时移除DB已不存在/停用的本地job"""
        if self._scheduler is None:
            return
        try:
            async with self._uow_factory() as uow:
                tasks = await uow.scheduled_task.get_all_enabled()
            expected_ids = {self._make_job_id(task.id) for task in tasks}
            # 移除已删除/停用任务的本地job(修复副本间停用不同步)
            for job in self._scheduler.get_jobs():
                if job.id.startswith(_JOB_ID_PREFIX) and job.id not in expected_ids:
                    self._scheduler.remove_job(job.id)
            added = 0
            for task in tasks:
                job_id = self._make_job_id(task.id)
                existing = self._scheduler.get_job(job_id)
                trigger = self._build_trigger(task)
                # 触发规则未变化则保留现有job,避免周期对账反复替换造成触发抖动
                # (CronTrigger.__str__不含时区,需额外比较timezone)
                same_trigger = (
                    existing is not None
                    and trigger is not None
                    and str(existing.trigger) == str(trigger)
                    and getattr(existing.trigger, "timezone", None) == getattr(trigger, "timezone", None)
                )
                if same_trigger:
                    continue
                if self._add_job_internal(task):
                    added += 1
                    await self._sync_next_run_at(task)
            logger.info(f"scheduler reconcile completed: loaded {len(tasks)} enabled tasks, successfully registered {added} jobs")
        except Exception as e:
            logger.error(f"scheduler reconcile failed (does not affect registered tasks): {e}", exc_info=True)

    def _add_job_internal(self, task: ScheduledTask) -> bool:
        """注册job(内部方法, 不含异常兜底), 返回是否成功"""
        if self._scheduler is None:
            return False
        trigger = self._build_trigger(task)
        if trigger is None:
            return False
        try:
            self._scheduler.add_job(
                func=self._executor.execute_scheduled,
                trigger=trigger,
                args=[task.id],
                id=self._make_job_id(task.id),
                replace_existing=True,
                misfire_grace_time=self._config.misfire_grace_seconds,
                coalesce=True,
                max_instances=1,
            )
            return True
        except Exception as e:
            logger.warning(f"task[{task.id}] failed to register job: {e}")
            return False

    async def add_job_for_task(self, task: ScheduledTask) -> None:
        """为任务注册/替换job(CRUD/启用后调用)

        Args:
            task: 任务对象
        """
        if not self.is_running:
            return
        # Q4事件触发: webhook/mcp_event类型无时间排程,由外部事件触发,不注册调度job
        if task.schedule_type in (ScheduleType.WEBHOOK, ScheduleType.MCP_EVENT):
            return
        if self._add_job_internal(task):
            await self._sync_next_run_at(task)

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
        if not task.enabled:
            await self.remove_job_for_task(task.id)
            await self._update_next_run_at_in_db(task.id, None)
            return
        await self.add_job_for_task(task)

    async def _sync_next_run_at(self, task: ScheduledTask) -> None:
        """读取job.next_run_time并同步到DB(冗余落库便于列表展示)"""
        if not self.is_running:
            return
        try:
            job = self._scheduler.get_job(self._make_job_id(task.id))
            next_run_naive = self._to_naive_local(job.next_run_time if job else None, task)
            await self._update_next_run_at_in_db(task.id, next_run_naive)
        except Exception as e:
            logger.warning(f"task[{task.id}] failed to sync next_run_at: {e}")

    async def _update_next_run_at_in_db(
            self, task_id: str, next_run_at: Optional[datetime],
    ) -> None:
        """更新DB中任务的next_run_at(naive datetime)"""
        try:
            async with self._uow_factory() as uow:
                await uow.scheduled_task.update_next_run_at(task_id, next_run_at)
        except Exception as e:
            logger.warning(f"task[{task_id}] failed to update next_run_at: {e}")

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