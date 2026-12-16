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

"""跨副本调度、一次性任务及时间同步回归测试"""
import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from typing import AsyncIterator
from unittest.mock import AsyncMock

import pytest
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.application.automation.scheduling.scheduler import TaskScheduler
from app.application.automation.service import AutomationService
from app.application.errors.exceptions import ValidationError
from app.domain.app_config.models.app_config import AutomationConfig
from app.interfaces.http.automation.scheduled_task_routes import update_scheduled_task
from app.interfaces.schemas.automation.automation import ScheduledTaskUpdateRequest
from app.domain.automation.models.automation import ScheduledTask, ScheduleType
from app.domain.ports.task.change_bus import TaskChangeEvent


class ScheduleStore:
    """模拟两个调度器共享的已提交任务和事务锁"""

    def __init__(self) -> None:
        self.task = ScheduledTask(user_id="u", name="daily", message="ping", schedule_type=ScheduleType.DAILY)
        self.lock = asyncio.Lock()
        self.executor = AsyncMock()

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[SimpleNamespace]:
        async with self.lock:
            yield SimpleNamespace(scheduled_task=self, commit=AsyncMock())

    async def get_by_id(self, task_id: str, *, for_update: bool = False) -> ScheduledTask:
        assert task_id == self.task.id
        return self.task.model_copy()

    async def get_all_enabled(self) -> list[ScheduledTask]:
        return [self.task.model_copy()] if self.task.enabled else []

    async def save(self, task: ScheduledTask) -> None:
        self.task = task.model_copy()

    async def update_next_run_at(self, task_id: str, next_run_at: datetime | None) -> None:
        assert task_id == self.task.id
        self.task.next_run_at = next_run_at

    def replica(self) -> TaskScheduler:
        scheduler = TaskScheduler(self.transaction, self.executor, AutomationConfig())
        scheduler._scheduler = AsyncIOScheduler()
        scheduler._scheduler.start(paused=True)
        return scheduler


@pytest.mark.asyncio
async def test_once_consumed_before_other_replica_and_reconcile() -> None:
    """第二个副本、重启以及连续对账都不能重放同一计划"""
    store = ScheduleStore()
    store.task.schedule_type = ScheduleType.ONCE
    store.task.timezone = "UTC"
    store.task.run_at = datetime.now(timezone.utc).replace(tzinfo=None)
    replicas = [store.replica(), store.replica()]
    try:
        for scheduler in replicas:
            await scheduler._reconcile()
        jobs = [scheduler._scheduler.get_jobs()[0] for scheduler in replicas]
        await asyncio.gather(jobs[0].func(*jobs[0].args), jobs[1].func(*jobs[1].args))
        assert store.executor.execute_scheduled.await_count == 1
        assert not store.task.enabled and store.task.next_run_at is None
        replicas.append(store.replica())
        for scheduler in replicas:
            await scheduler._reconcile()
            assert not scheduler._scheduler.get_jobs()
    finally:
        for scheduler in replicas:
            await scheduler.shutdown()


@pytest.mark.asyncio
@pytest.mark.parametrize("path", ["local", "change", "reconcile"])
@pytest.mark.parametrize("mode", [ScheduleType.WEBHOOK, ScheduleType.MCP_EVENT])
async def test_event_mode_removes_job_and_rejects_old_callback(path: str, mode: ScheduleType) -> None:
    """本地、远端和周期同步都要移除旧排程，已提交的旧回调也必须退出"""
    store = ScheduleStore()
    scheduler = store.replica()
    try:
        await scheduler._reconcile()
        job = scheduler._scheduler.get_jobs()[0]
        store.task.schedule_type = mode
        if path == "local":
            await scheduler.reschedule_job_for_task(store.task.model_copy())
        elif path == "change":
            await scheduler._apply_change(TaskChangeEvent(store.task.id, "upsert"))
        else:
            await scheduler._reconcile()
        assert scheduler._scheduler.get_jobs() == []
        assert store.task.next_run_at is None
        await job.func(*job.args)
        store.executor.execute_scheduled.assert_not_awaited()
    finally:
        await scheduler.shutdown()


@pytest.mark.asyncio
async def test_recurring_time_tracks_job_after_fire_and_reconcile() -> None:
    """按任务时区跨日推进并纠正数据库漂移，旧时区和已停用的回调失效"""
    store = ScheduleStore()
    scheduler = store.replica()
    try:
        await scheduler._reconcile()
        job = scheduler._scheduler.get_jobs()[0]
        previous = store.task.next_run_at
        job.modify(next_run_time=job.next_run_time + timedelta(days=1))
        await job.func(*job.args)
        assert store.task.next_run_at == previous + timedelta(days=1)
        store.task.next_run_at = previous
        await scheduler._reconcile()
        assert store.task.next_run_at == previous + timedelta(days=1)
        store.task.timezone = "UTC"
        await job.func(*job.args)
        store.task.enabled = False
        store.task.timezone = "Asia/Shanghai"
        await job.func(*job.args)
        assert store.executor.execute_scheduled.await_count == 1
    finally:
        await scheduler.shutdown()


@pytest.mark.asyncio
async def test_expired_once_is_not_rearmed_and_manual_trigger_remains_available() -> None:
    """超过漏跑宽限后不再挂载，手动调用仍可用"""
    store = ScheduleStore()
    store.task.schedule_type = ScheduleType.ONCE
    store.task.timezone = "UTC"
    store.task.run_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=1)
    store.task.next_run_at = store.task.run_at
    scheduler = store.replica()
    try:
        await scheduler._reconcile()
        assert not scheduler._scheduler.get_jobs()
        assert not store.task.enabled and store.task.next_run_at is None
        service = AutomationService(store.transaction, scheduler, store.executor, AutomationConfig())
        await service.trigger_scheduled_task("u", store.task.id)
        store.executor.trigger.assert_awaited_once()
    finally:
        await scheduler.shutdown()


@pytest.mark.asyncio
async def test_clear_optional_fields_and_preserve_omitted_fields() -> None:
    """从更新请求到回读区分缺省、空值和赋值"""
    store = ScheduleStore()
    store.task.schedule_type = ScheduleType.WEBHOOK
    store.task.routine_id = "routine"
    service = AutomationService(store.transaction, AsyncMock(), store.executor, AutomationConfig())
    task_id = store.task.id
    settings = ScheduledTaskUpdateRequest(
        webhook_direct_session_id="s", quiet_hours_start="21:00", quiet_hours_end="05:00",
    )
    await update_scheduled_task(task_id, settings, "u", service)
    assert store.task.routine_id == "routine"
    assert store.task.webhook_direct_session_id == "s"
    assert store.task.quiet_hours_start == "21:00"
    clear = ScheduledTaskUpdateRequest(
        routine_id=None, webhook_direct_session_id=None, quiet_hours_start=None, quiet_hours_end=None,
    )
    await update_scheduled_task(task_id, clear, "u", service)
    saved = await service.get_scheduled_task("u", task_id)
    assert saved.routine_id is saved.webhook_direct_session_id is None
    assert saved.quiet_hours_start is saved.quiet_hours_end is None
    with pytest.raises(ValidationError):
        await update_scheduled_task(task_id, ScheduledTaskUpdateRequest(name=None), "u", service)
    assert store.task.name == "daily"


@pytest.mark.asyncio
@pytest.mark.parametrize("fields", [
    {"schedule_type": ScheduleType.CRON, "cron_expression": "bad cron"},
    {"schedule_type": ScheduleType.CRON, "cron_expression": "72 * * * *"},
    {"schedule_type": ScheduleType.DAILY, "time_of_day": "25:10"},
    {"schedule_type": ScheduleType.WEEKLY, "weekdays": [1], "time_of_day": "bad"},
])
async def test_invalid_schedules_never_replace_saved_job(fields: dict) -> None:
    """创建和编辑复用挂载校验，非法计划保留原任务"""
    store = ScheduleStore()
    scheduler = AsyncMock()
    service = AutomationService(store.transaction, scheduler, store.executor, AutomationConfig())
    original = store.task.model_copy()
    with pytest.raises(ValidationError):
        await service.create_scheduled_task("u", "wrong", "ping", [], **fields)
    with pytest.raises(ValidationError):
        await service.update_scheduled_task("u", original.id, **fields)
    assert store.task == original
    scheduler.add_job_for_task.assert_not_awaited()
    scheduler.reschedule_job_for_task.assert_not_awaited()


@pytest.mark.asyncio
async def test_cron_enable_and_valid_five_fields() -> None:
    """旧的非法任务不能直接启用，修正五段表达式后可挂载"""
    store = ScheduleStore()
    store.task.schedule_type = ScheduleType.CRON
    store.task.enabled = False
    store.task.cron_expression = "broken"
    scheduler = store.replica()
    try:
        service = AutomationService(store.transaction, scheduler, store.executor, AutomationConfig())
        with pytest.raises(ValidationError):
            await service.enable_scheduled_task("u", store.task.id)
        assert not store.task.enabled
        await service.update_scheduled_task("u", store.task.id, cron_expression="15 8 * * mon", enabled=True)
        assert store.task.next_run_at.hour == 8
        assert store.task.next_run_at.minute == 15
    finally:
        await scheduler.shutdown()
