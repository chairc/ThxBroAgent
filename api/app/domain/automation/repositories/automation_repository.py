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

"""自动化任务仓储协议定义: 定时任务 / 模板任务 / 任务执行记录

风格对齐 domain/repositories/session_repository.py, 采用 Protocol 定义接口。
"""
from datetime import datetime
from typing import List, Optional, Protocol, Tuple

from app.domain.automation.models.automation import (
    ScheduledTask,
    TemplateTask,
    TaskExecution,
    TaskType,
)
from app.domain.automation.models.routine import Routine


class ScheduledTaskRepository(Protocol):
    """定时任务仓储协议"""

    async def save(self, task: ScheduledTask) -> None:
        """保存自动化任务

        Args:
            task: 参数
        """
        ...

    async def get_by_id(self, task_id: str, *, for_update: bool = False) -> Optional[ScheduledTask]:
        """读取排程，修改或消费时锁定同一行直到事务结束"""
        ...

    async def get_by_user(self, user_id: str) -> List[ScheduledTask]:
        """按用户查询自动化任务

        Args:
            user_id: 用户 ID
        """
        ...

    async def get_all_enabled(self) -> List[ScheduledTask]:
        """查询所有启用的定时任务(调度器reconcile用, 不限用户)"""
        ...

    async def delete_by_id(self, task_id: str) -> None:
        """按 ID 删除自动化任务

        Args:
            task_id: 任务 ID
        """
        ...

    async def update_last_run_at(self, task_id: str, run_at: datetime) -> None:
        """更新最近执行时间

        Args:
            task_id: 任务 ID
            run_at: 参数
        """
        ...

    async def update_next_run_at(self, task_id: str, next_run_at: Optional[datetime]) -> None:
        """更新下次执行时间

        Args:
            task_id: 任务 ID
            next_run_at: 参数
        """
        ...

    async def list_mcp_event_server_names(self) -> List[str]:
        """查询启用mcp_event任务订阅的MCP服务名(去重,订阅器reconcile用)"""
        ...

    async def get_enabled_by_mcp_server(self, server_name: str) -> List[ScheduledTask]:
        """查询 MCP 服务下启用的记录

        Args:
            server_name: 参数
        """
        ...


class TemplateTaskRepository(Protocol):
    """模板任务仓储协议"""

    async def save(self, task: TemplateTask) -> None:
        """保存自动化任务

        Args:
            task: 参数
        """
        ...

    async def get_by_id(self, task_id: str) -> Optional[TemplateTask]:
        """按 ID 查询自动化任务

        Args:
            task_id: 任务 ID
        """
        ...

    async def get_by_user(self, user_id: str) -> List[TemplateTask]:
        """按用户查询自动化任务

        Args:
            user_id: 用户 ID
        """
        ...

    async def delete_by_id(self, task_id: str) -> None:
        """按 ID 删除自动化任务

        Args:
            task_id: 任务 ID
        """
        ...

    async def update_last_triggered_at(self, task_id: str, triggered_at: datetime) -> None:
        """更新最近触发时间

        Args:
            task_id: 任务 ID
            triggered_at: 参数
        """
        ...


class TaskExecutionRepository(Protocol):
    """任务执行记录仓储协议"""

    async def save(self, execution: TaskExecution) -> None:
        """保存自动化任务

        Args:
            execution: 参数
        """
        ...

    async def set_session_id(self, execution_id: str, session_id: str) -> None:
        """设置会话绑定

        Args:
            execution_id: 参数
            session_id: 会话 ID
        """
        ...

    async def get_by_id(self, execution_id: str) -> Optional[TaskExecution]:
        """按 ID 查询自动化任务

        Args:
            execution_id: 参数
        """
        ...

    async def get_by_task(
        self, task_id: str, task_type: TaskType, limit: int = 50,
        status: Optional[str] = None, trigger_type: Optional[str] = None,
    ) -> List[TaskExecution]:
        """按任务查询绑定

        Args:
            task_id: 任务 ID
            task_type: 参数
            limit: 返回数量上限
            status: 状态
            trigger_type: 参数
        """
        ...

    async def get_by_user(
        self, user_id: str, limit: int = 50,
        status: Optional[str] = None, trigger_type: Optional[str] = None,
        task_id: Optional[str] = None,
    ) -> List[TaskExecution]:
        """按用户查询自动化任务

        Args:
            user_id: 用户 ID
            limit: 返回数量上限
            status: 状态
            trigger_type: 参数
            task_id: 任务 ID
        """
        ...

    async def get_by_user_paginated(
        self, user_id: str, offset: int, limit: int,
        status: Optional[str] = None, trigger_type: Optional[str] = None,
        task_id: Optional[str] = None, task_name: Optional[str] = None,
    ) -> Tuple[List[TaskExecution], int]:
        """按用户分页查询自动化任务

        Args:
            user_id: 用户 ID
            offset: 偏移量
            limit: 返回数量上限
            status: 状态
            trigger_type: 参数
            task_id: 任务 ID
            task_name: 参数
        """
        ...

    async def get_running_by_task(
        self, task_id: str, task_type: TaskType,
    ) -> Optional[TaskExecution]:
        """查询任务下运行中的记录

        Args:
            task_id: 任务 ID
            task_type: 参数
        """
        ...

    async def claim_running(
        self,
        execution: TaskExecution,
        now: datetime,
        stale_before: datetime,
    ) -> bool:
        """认领可运行的任务

        Args:
            execution: 参数
            now: 当前时间
            stale_before: 参数
        """
        ...

    async def renew_lease(
        self,
        execution_id: str,
        worker_id: str,
        lease_expires_at: datetime,
    ) -> bool:
        """续期租约

        Args:
            execution_id: 参数
            worker_id: 参数
            lease_expires_at: 参数
        """
        ...

    async def finalize_running(
        self,
        execution_id: str,
        worker_id: str,
        status: str,
        error: Optional[str],
        finished_at: datetime,
    ) -> bool:
        """收口运行中的任务

        Args:
            execution_id: 参数
            worker_id: 参数
            status: 状态
            error: 参数
            finished_at: 参数
        """
        ...

    async def fail_expired_running(
        self,
        now: datetime,
        stale_before: datetime,
        error: str,
    ) -> int:
        """把超时的运行中任务置为失败

        Args:
            now: 当前时间
            stale_before: 参数
            error: 参数
        """
        ...

    async def get_all_running(self) -> List[TaskExecution]:
        """查询所有执行中的记录(诊断/兼容用)"""
        ...

    async def delete_by_id(self, execution_id: str) -> None:
        """按 ID 删除自动化任务

        Args:
            execution_id: 参数
        """
        ...

    async def delete_by_task(self, task_id: str, task_type: TaskType) -> None:
        """按任务删除绑定

        Args:
            task_id: 任务 ID
            task_type: 参数
        """
        ...


class RoutineRepository(Protocol):
    """Q5例程仓储协议"""

    async def save(self, routine: Routine) -> None:
        """保存自动化任务

        Args:
            routine: 参数
        """
        ...

    async def get_by_id(self, routine_id: str) -> Optional[Routine]:
        """按 ID 查询自动化任务

        Args:
            routine_id: 参数
        """
        ...

    async def get_by_user(self, user_id: str) -> List[Routine]:
        """按用户查询自动化任务

        Args:
            user_id: 用户 ID
        """
        ...

    async def count_task_bindings(self, routine_id: str) -> int:
        """统计任务绑定数

        Args:
            routine_id: 参数
        """
        ...

    async def delete_by_id(self, routine_id: str) -> None:
        """按 ID 删除自动化任务

        Args:
            routine_id: 参数
        """
        ...
