#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""定时任务子域：CRUD、启停、手动触发与调度字段校验。"""
from app.application.errors.exceptions import ValidationError
from app.domain.automation.models.automation import ScheduleType, ScheduledTask, TaskExecution, TaskExecutionEnv, TaskType, TriggerType
from datetime import datetime
from typing import List, Optional, Tuple
from app.application.automation.base import logger
from app.application.automation.constants import _EVENT_SCHEDULE_TYPES
from app.core.i18n import localized


def _validate_event_fields(
        schedule_type: ScheduleType, mcp_server_name: Optional[str],
) -> None:
    """校验事件类型专属必填项(mcp_event必须绑定MCP服务名)"""
    if schedule_type == ScheduleType.MCP_EVENT and not (mcp_server_name or "").strip():
        raise ValidationError("mcp_event tasks must specify the subscribed MCP service name (mcp_server_name)")

def _normalize_quiet_hours(
        start: Optional[str], end: Optional[str],
) -> Tuple[Optional[str], Optional[str]]:
    """规范化静默时段(需同时提供或同时为空,格式HH:MM)"""
    start_text = (start or "").strip()
    end_text = (end or "").strip()
    if not start_text and not end_text:
        return None, None
    if not start_text or not end_text:
        raise ValidationError("Quiet hours require both start and end times (quiet_hours_start/quiet_hours_end)")
    try:
        datetime.strptime(start_text, "%H:%M")
        datetime.strptime(end_text, "%H:%M")
    except ValueError:
        raise ValidationError("Quiet hours must be in HH:MM format (e.g. 22:00-06:00)")
    return start_text, end_text

def _validate_cidrs(cidrs: List[str]) -> List[str]:
    """校验并规范化来源IP白名单(非法CIDR直接拒绝,防配置漂移)"""
    import ipaddress as _ipaddress

    normalized: List[str] = []
    for raw in cidrs or []:
        text = str(raw).strip()
        if not text:
            continue
        try:
            _ipaddress.ip_network(text, strict=False)
        except ValueError:
            raise ValidationError(localized("Invalid CIDR in the source IP allowlist: {text}", text=text))
        normalized.append(text)
    return normalized

def _normalize_event_methods(methods: List[str]) -> List[str]:
    """规范化MCP通知方法白名单(去空白去重保序)"""
    seen = set()
    normalized: List[str] = []
    for raw in methods or []:
        text = str(raw).strip()
        if text and text not in seen:
            seen.add(text)
            normalized.append(text)
    return normalized

def _validate_schedule_fields(
        schedule_type: ScheduleType,
        time_of_day: str,
        weekdays: List[int],
        day_of_month: Optional[int],
        run_at: Optional[datetime],
        cron_expression: Optional[str],
) -> None:
    """校验调度策略必填字段(缺失→422 ValidationError)"""
    # Q4: 事件类型由外部事件触发,无时间排程字段,直接放行
    if schedule_type in _EVENT_SCHEDULE_TYPES:
        return
    if schedule_type == ScheduleType.ONCE and not run_at:
        raise ValidationError("One-off tasks must set the execution time (run_at)")
    if schedule_type == ScheduleType.WEEKLY and not weekdays:
        raise ValidationError("Weekly tasks must set the weekdays")
    if schedule_type == ScheduleType.MONTHLY and not day_of_month:
        raise ValidationError("Monthly tasks must set the day of month (day_of_month)")
    if schedule_type == ScheduleType.CRON and not cron_expression:
        raise ValidationError("Cron tasks must set a cron expression (cron_expression)")
    # 校验weekdays范围
    if weekdays:
        for w in weekdays:
            if w < 0 or w > 6:
                raise ValidationError("The weekday value must be between 0 and 6 (0 = Monday, 6 = Sunday)")
    # 校验day_of_month范围
    if day_of_month is not None:
        if day_of_month < 1 or day_of_month > 31:
            raise ValidationError("The day value must be between 1 and 31")


class ScheduledTaskMixin:
    """定时任务子域：CRUD、启停、手动触发与调度字段校验。"""

    # ==================== 定时任务 ====================

    async def create_scheduled_task(
            self,
            user_id: str,
            name: str,
            message: str,
            attachments: List[str],
            schedule_type: ScheduleType,
            time_of_day: str = "09:00",
            weekdays: Optional[List[int]] = None,
            day_of_month: Optional[int] = None,
            run_at: Optional[datetime] = None,
            cron_expression: Optional[str] = None,
            timezone: str = "Asia/Shanghai",
            execution_env: TaskExecutionEnv = TaskExecutionEnv.AUTO,
            enabled: bool = True,
            webhook_direct_session_id: Optional[str] = None,
            quiet_hours_start: Optional[str] = None,
            quiet_hours_end: Optional[str] = None,
            webhook_allowed_cidrs: Optional[List[str]] = None,
            mcp_server_name: Optional[str] = None,
            mcp_event_methods: Optional[List[str]] = None,
            mcp_event_keyword: Optional[str] = None,
            routine_id: Optional[str] = None,
    ) -> ScheduledTask:
        """创建定时任务并同步注册调度job

        Args:
            user_id: 用户 ID
            name: 名称
            message: 消息内容
            attachments: 附件列表
            schedule_type: 调度类型
            time_of_day: 执行时刻
            weekdays: 星期集合
            day_of_month: 每月日期
            run_at: 执行时间
            cron_expression: Cron 表达式
            timezone: 时区
            execution_env: 执行环境
            enabled: 是否启用
            webhook_direct_session_id: Webhook 直连会话 ID
            quiet_hours_start: 免打扰开始时点
            quiet_hours_end: 免打扰结束时点
            webhook_allowed_cidrs: Webhook 允许的 CIDR 列表
            mcp_server_name: MCP 服务端名称
            mcp_event_methods: MCP 事件方法列表
            mcp_event_keyword: MCP 事件关键词
            routine_id: 例行任务 ID
        """
        _validate_schedule_fields(schedule_type, time_of_day, weekdays, day_of_month, run_at, cron_expression)
        _validate_event_fields(schedule_type, mcp_server_name)
        task = ScheduledTask(
            user_id=user_id,
            name=name,
            message=message,
            attachments=attachments or [],
            schedule_type=schedule_type,
            time_of_day=time_of_day,
            weekdays=weekdays or [],
            day_of_month=day_of_month,
            run_at=run_at,
            cron_expression=cron_expression,
            timezone=timezone,
            execution_env=execution_env,
            enabled=enabled,
        )
        # Q5例程绑定: 归属校验通过才落绑定(非属主/不存在直接拒绝,防误绑)
        if routine_id:
            routine = await self._get_owned_routine(user_id, routine_id)
            task.routine_id = routine.id
        # Q4事件过滤(webhook与mcp_event共用): 静默时段 + 来源IP白名单
        task.quiet_hours_start, task.quiet_hours_end = _normalize_quiet_hours(
            quiet_hours_start, quiet_hours_end,
        )
        task.webhook_allowed_cidrs = _validate_cidrs(webhook_allowed_cidrs or [])
        # Q4事件触发(webhook类型): 服务端生成签名密钥 + B3直通会话配置(其余类型忽略)
        if schedule_type == ScheduleType.WEBHOOK:
            import uuid as _uuid
            task.webhook_secret = _uuid.uuid4().hex
            task.webhook_direct_session_id = (
                webhook_direct_session_id.strip() if webhook_direct_session_id else None
            )
        # Q4 MCP事件订阅(mcp_event类型): 服务名必填(已校验),方法白名单/关键词空=不过滤
        elif schedule_type == ScheduleType.MCP_EVENT:
            task.mcp_server_name = (mcp_server_name or "").strip()
            task.mcp_event_methods = _normalize_event_methods(mcp_event_methods)
            task.mcp_event_keyword = (mcp_event_keyword or "").strip() or None
            task.webhook_direct_session_id = (
                webhook_direct_session_id.strip() if webhook_direct_session_id else None
            )
        async with self._uow_factory() as uow:
            await uow.scheduled_task.save(task)
        # webhook类型add_job_for_task内部跳过(无时间排程),其余类型注册调度
        if enabled:
            await self._scheduler.add_job_for_task(task)
        # 广播到其他API副本,保持多副本内存排程一致
        await self._scheduler.notify_task_changed(task.id, "upsert")
        logger.info(f"user[{user_id}] created scheduled task[{task.id}]: {name}")
        return task

    async def get_scheduled_task(self, user_id: str, task_id: str) -> ScheduledTask:
        """获取定时任务详情(含归属校验)

        Args:
            user_id: 用户 ID
            task_id: 任务 ID
        """
        return await self._get_owned_scheduled_task(user_id, task_id)

    async def list_scheduled_tasks(self, user_id: str) -> List[ScheduledTask]:
        """查询用户的所有定时任务

        Args:
            user_id: 用户 ID
        """
        async with self._uow_factory() as uow:
            return await uow.scheduled_task.get_by_user(user_id)

    async def update_scheduled_task(
            self, user_id: str, task_id: str, **updates,
    ) -> ScheduledTask:
        """更新定时任务(重算next_run, 重排job)

        Args:
            user_id: 用户 ID
            task_id: 任务 ID
        """
        # 例程校验需要独立服务，避免在持有行锁时再申请连接。
        if "routine_id" in updates:
            routine_id = (updates["routine_id"] or "").strip()
            updates["routine_id"] = (await self._get_owned_routine(user_id, routine_id)).id if routine_id else None
        async with self._uow_factory() as uow:
            task = await self._get_owned_scheduled_task(user_id, task_id, locked_repo=uow.scheduled_task)
            self._apply_task_updates(task, updates)
            await uow.scheduled_task.save(task)
        await self._scheduler.reschedule_job_for_task(task)
        await self._scheduler.notify_task_changed(task.id, "upsert" if task.enabled else "delete")
        logger.info(f"user[{user_id}] updated scheduled task[{task_id}]")
        return task

    @staticmethod
    def _apply_task_updates(task: ScheduledTask, updates: dict) -> None:
        """合并提交字段后校验完整排程"""
        if "schedule_type" in updates:
            task.schedule_type = updates["schedule_type"]
        if "time_of_day" in updates:
            task.time_of_day = updates["time_of_day"]
        if "weekdays" in updates:
            task.weekdays = updates["weekdays"] or []
        if "day_of_month" in updates:
            task.day_of_month = updates["day_of_month"]
        if "run_at" in updates:
            task.run_at = updates["run_at"]
        if "cron_expression" in updates:
            task.cron_expression = updates["cron_expression"]
        if "timezone" in updates:
            task.timezone = updates["timezone"]
        if "execution_env" in updates:
            task.execution_env = updates["execution_env"]
        if "name" in updates:
            task.name = updates["name"]
        if "message" in updates:
            task.message = updates["message"]
        if "attachments" in updates:
            task.attachments = updates["attachments"] or []
        if "enabled" in updates:
            task.enabled = updates["enabled"]
        # Q4事件过滤: 静默时段与来源白名单对所有任务类型可配置(仅事件触发路径生效)
        if "quiet_hours_start" in updates:
            task.quiet_hours_start = (updates["quiet_hours_start"] or "").strip() or None
        if "quiet_hours_end" in updates:
            task.quiet_hours_end = (updates["quiet_hours_end"] or "").strip() or None
        if "webhook_allowed_cidrs" in updates:
            task.webhook_allowed_cidrs = _validate_cidrs(
                updates["webhook_allowed_cidrs"] or [],
            )
        # Q4 MCP事件订阅配置: 非mcp_event类型统一清空(防类型切换后残留配置)
        if "mcp_server_name" in updates:
            task.mcp_server_name = (updates["mcp_server_name"] or "").strip() or None
        if "mcp_event_methods" in updates:
            task.mcp_event_methods = _normalize_event_methods(
                updates["mcp_event_methods"] or [],
            )
        if "mcp_event_keyword" in updates:
            task.mcp_event_keyword = (updates["mcp_event_keyword"] or "").strip() or None
        # Q4-B3事件直通: 仅事件类型(webhook/mcp_event)生效,其余类型清空防配置漂移
        if "webhook_direct_session_id" in updates:
            raw_direct = updates["webhook_direct_session_id"]
            task.webhook_direct_session_id = (
                raw_direct.strip() or None
                if task.schedule_type in _EVENT_SCHEDULE_TYPES and raw_direct
                else None
            )
        if "routine_id" in updates:
            task.routine_id = updates["routine_id"]
        if not task.enabled or task.schedule_type in _EVENT_SCHEDULE_TYPES:
            task.next_run_at = None
        task.updated_at = datetime.now()

        # Q4事件类型收敛: 非mcp_event清空订阅配置(防类型切换残留);webhook密钥缺失时补齐
        if task.schedule_type != ScheduleType.MCP_EVENT:
            task.mcp_server_name = None
            task.mcp_event_methods = []
            task.mcp_event_keyword = None
        if task.schedule_type not in _EVENT_SCHEDULE_TYPES:
            task.webhook_direct_session_id = None
        if task.schedule_type == ScheduleType.WEBHOOK and not task.webhook_secret:
            import uuid as _uuid
            task.webhook_secret = _uuid.uuid4().hex
        task.quiet_hours_start, task.quiet_hours_end = _normalize_quiet_hours(
            task.quiet_hours_start, task.quiet_hours_end,
        )
        _validate_event_fields(task.schedule_type, task.mcp_server_name)

        _validate_schedule_fields(
            task.schedule_type, task.time_of_day, task.weekdays,
            task.day_of_month, task.run_at, task.cron_expression,
        )

    async def delete_scheduled_task(self, user_id: str, task_id: str) -> None:
        """删除定时任务(级联删历史, 移除job)

        Args:
            user_id: 用户 ID
            task_id: 任务 ID
        """
        await self._get_owned_scheduled_task(user_id, task_id)
        await self._scheduler.remove_job_for_task(task_id)
        async with self._uow_factory() as uow:
            await uow.task_execution.delete_by_task(task_id, TaskType.SCHEDULED)
            await uow.scheduled_task.delete_by_id(task_id)
        # DB删除提交后再广播,避免其他副本按旧数据重挂job
        await self._scheduler.notify_task_changed(task_id, "delete")
        logger.info(f"user[{user_id}] deleted scheduled task[{task_id}]")

    async def enable_scheduled_task(self, user_id: str, task_id: str) -> None:
        """启用定时任务(挂载job)

        Args:
            user_id: 用户 ID
            task_id: 任务 ID
        """
        async with self._uow_factory() as uow:
            task = await self._get_owned_scheduled_task(user_id, task_id, locked_repo=uow.scheduled_task)
            task.enabled = True
            task.updated_at = datetime.now()
            await uow.scheduled_task.save(task)
        await self._scheduler.add_job_for_task(task)
        await self._scheduler.notify_task_changed(task_id, "upsert")
        logger.info(f"user[{user_id}] enabled scheduled task[{task_id}]")

    async def disable_scheduled_task(self, user_id: str, task_id: str) -> None:
        """停用定时任务(移除job)

        Args:
            user_id: 用户 ID
            task_id: 任务 ID
        """
        async with self._uow_factory() as uow:
            task = await self._get_owned_scheduled_task(user_id, task_id, locked_repo=uow.scheduled_task)
            task.enabled = False
            task.next_run_at = None
            task.updated_at = datetime.now()
            await uow.scheduled_task.save(task)
        await self._scheduler.remove_job_for_task(task_id)
        await self._scheduler.notify_task_changed(task_id, "delete")
        logger.info(f"user[{user_id}] disabled scheduled task[{task_id}]")

    async def trigger_scheduled_task(self, user_id: str, task_id: str) -> TaskExecution:
        """手动立即执行定时任务一次(不影响既定排程)

        Args:
            user_id: 用户 ID
            task_id: 任务 ID
        """
        await self._get_owned_scheduled_task(user_id, task_id)
        return await self._executor.trigger(
            task_type=TaskType.SCHEDULED,
            task_id=task_id,
            trigger_type=TriggerType.MANUAL,
        )
