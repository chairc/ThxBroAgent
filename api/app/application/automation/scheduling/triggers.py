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

"""定时任务保存和挂载共用的触发器构造规则"""
from datetime import datetime
from typing import Optional

import pytz
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.date import DateTrigger

from app.application.automation.constants import _EVENT_SCHEDULE_TYPES
from app.application.errors.exceptions import ValidationError
from app.domain.automation.models.automation import ScheduledTask, ScheduleType


def build_time_trigger(
        task: ScheduledTask, timezone: Optional[pytz.BaseTzInfo] = None,
) -> CronTrigger | DateTrigger | None:
    """按任务本地时间解析排程，事件类任务不需要时间触发器

    Raises:
        ValidationError: 时间或表达式不符合当前调度类型的要求
    """
    mode = task.schedule_type
    if mode in _EVENT_SCHEDULE_TYPES:
        return None
    if timezone is None:
        try:
            timezone = pytz.timezone(task.timezone)
        except pytz.UnknownTimeZoneError as exc:
            raise ValidationError("Invalid task timezone") from exc

    if mode == ScheduleType.ONCE:
        if not task.run_at:
            raise ValidationError("One-off tasks must set the execution time (run_at)")
        if task.run_at.tzinfo is not None:
            raise ValidationError("Use local time without a timezone for run_at")
        return DateTrigger(run_date=timezone.localize(task.run_at), timezone=timezone)

    if mode == ScheduleType.CRON:
        if not task.cron_expression:
            raise ValidationError("Cron tasks must set a cron expression (cron_expression)")
        try:
            return CronTrigger.from_crontab(task.cron_expression, timezone=timezone)
        except (ValueError, TypeError, OverflowError) as exc:
            raise ValidationError("Invalid five-field cron expression") from exc

    try:
        time = datetime.strptime(task.time_of_day, "%H:%M")
    except (ValueError, TypeError) as exc:
        raise ValidationError("Task time must be in HH:MM format") from exc
    if mode == ScheduleType.WEEKLY:
        if not task.weekdays:
            raise ValidationError("Weekly tasks must set the weekdays")
        for day in task.weekdays:
            if not 0 <= day <= 6:
                raise ValidationError("The weekday value must be between 0 and 6 (0 = Monday, 6 = Sunday)")
        weekdays = ",".join(str(day) for day in task.weekdays)
        return CronTrigger(day_of_week=weekdays, hour=time.hour, minute=time.minute, timezone=timezone)
    if mode == ScheduleType.MONTHLY:
        if task.day_of_month is None:
            raise ValidationError("Monthly tasks must set the day of month (day_of_month)")
        if not 1 <= task.day_of_month <= 31:
            raise ValidationError("The day value must be between 1 and 31")
        return CronTrigger(day=task.day_of_month, hour=time.hour, minute=time.minute, timezone=timezone)
    return CronTrigger(hour=time.hour, minute=time.minute, timezone=timezone)
