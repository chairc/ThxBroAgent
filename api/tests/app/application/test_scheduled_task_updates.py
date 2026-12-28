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

"""ScheduledTaskMixin._apply_task_updates 拆分后的特征测试。

锁定字段合并、静默时段/CIDR/事件配置规范化、事件类型收敛、
webhook 密钥补齐、direct session 仅事件类型生效与排程校验行为。
"""
from datetime import datetime

import pytest

from app.application.automation.scheduling.scheduled_tasks import ScheduledTaskMixin
from app.application.errors.exceptions import ValidationError
from app.domain.automation.models.automation import ScheduleType, ScheduledTask, TaskExecutionEnv


def _task(**overrides):
    data = {
        "user_id": "u1",
        "name": "任务",
        "message": "消息",
        "schedule_type": ScheduleType.DAILY,
        "time_of_day": "09:00",
    }
    data.update(overrides)
    return ScheduledTask(**data)


def test_apply_updates_merges_direct_and_special_fields():
    """直接字段与附件/静默时段/CIDR/MCP 配置按既有规范化合并并触发排程校验"""
    task = _task()

    ScheduledTaskMixin._apply_task_updates(task, {
        "name": "新名称",
        "message": "新消息",
        "time_of_day": "10:30",
        "timezone": "UTC",
        "execution_env": TaskExecutionEnv.LOCAL_NODE,
        "attachments": None,
        "weekdays": None,
        "quiet_hours_start": " 22:00 ",
        "quiet_hours_end": "06:00",
        "webhook_allowed_cidrs": ["10.0.0.0/8"],
        "enabled": True,
    })

    assert task.name == "新名称"
    assert task.message == "新消息"
    assert task.time_of_day == "10:30"
    assert task.timezone == "UTC"
    assert task.execution_env == TaskExecutionEnv.LOCAL_NODE
    assert task.attachments == []
    assert task.weekdays == []
    assert task.quiet_hours_start == "22:00"
    assert task.quiet_hours_end == "06:00"
    assert task.webhook_allowed_cidrs == ["10.0.0.0/8"]
    assert task.next_run_at is None  # enabled False path covered below


def test_apply_updates_none_enabled_clears_next_run_and_invalid_quiet_rejected():
    """停用清空 next_run_at；孤立静默时段被校验拒绝且不静默通过"""
    task = _task(next_run_at=datetime(2030, 1, 1, 0, 0))

    ScheduledTaskMixin._apply_task_updates(task, {"enabled": False})

    assert task.enabled is False
    assert task.next_run_at is None

    with pytest.raises(ValidationError):
        ScheduledTaskMixin._apply_task_updates(_task(), {"quiet_hours_start": "22:00"})

    with pytest.raises(ValidationError):
        ScheduledTaskMixin._apply_task_updates(_task(), {"webhook_allowed_cidrs": ["bad-cidr"]})


def test_apply_updates_webhook_generates_secret_and_direct_session_rule():
    """webhook 首次保存补齐密钥；direct session 仅事件类型保留，非事件类型清空"""
    task = _task(schedule_type=ScheduleType.DAILY)

    ScheduledTaskMixin._apply_task_updates(task, {
        "schedule_type": ScheduleType.WEBHOOK,
        "webhook_direct_session_id": "  sess-1  ",
    })

    assert task.schedule_type == ScheduleType.WEBHOOK
    assert task.webhook_secret
    assert task.webhook_direct_session_id == "sess-1"
    assert task.next_run_at is None

    ScheduledTaskMixin._apply_task_updates(task, {
        "schedule_type": ScheduleType.DAILY,
        "webhook_direct_session_id": "sess-2",
    })
    assert task.webhook_direct_session_id is None


def test_apply_updates_mcp_event_clears_when_switching_type():
    """切换出 mcp_event 时清空订阅配置；mcp_event 缺少服务名被拒绝"""
    task = _task(schedule_type=ScheduleType.WEBHOOK)
    task.mcp_server_name = "crm"

    ScheduledTaskMixin._apply_task_updates(task, {
        "schedule_type": ScheduleType.WEBHOOK,
        "mcp_server_name": "  crm  ",
        "mcp_event_methods": ["notify/a", " notify/a ", ""],
        "mcp_event_keyword": "  urgent ",
    })
    assert task.mcp_server_name is None
    assert task.mcp_event_methods == []
    assert task.mcp_event_keyword is None

    with pytest.raises(ValidationError):
        ScheduledTaskMixin._apply_task_updates(_task(), {
            "schedule_type": ScheduleType.MCP_EVENT,
            "mcp_server_name": "   ",
        })
