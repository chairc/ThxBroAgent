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

"""自动化任务应用服务门面

职责:
- 定时任务 CRUD/启停/触发与执行历史查询
- 模板任务 CRUD/触发
- Webhook / MCP 事件触发
- 变更后同步 TaskScheduler，执行经 TaskExecutor
"""
from typing import Any, Callable, Optional

from app.application.automation.base import AutomationBaseMixin
from app.application.automation.events.dispatch import EventDispatchMixin
from app.application.automation.events.mcp_events import MCPEventMixin
from app.application.automation.events.webhook import WebhookEventMixin
from app.application.automation.executions.queries import ExecutionQueryMixin
from app.application.automation.scheduling.executor import TaskExecutor
from app.application.automation.scheduling.scheduler import TaskScheduler
from app.application.automation.scheduling.scheduled_tasks import ScheduledTaskMixin
from app.application.automation.templates.template_tasks import TemplateTaskMixin
from app.domain.app_config.models.app_config import AutomationConfig
from app.domain.automation.webhook_semantic_filter import WebhookSemanticFilter
from app.domain.ports.storage.uow import IUnitOfWork


class AutomationService(
    AutomationBaseMixin,
    ScheduledTaskMixin,
    TemplateTaskMixin,
    WebhookEventMixin,
    MCPEventMixin,
    EventDispatchMixin,
    ExecutionQueryMixin,
):
    """自动化任务应用服务"""

    def __init__(
            self,
            uow_factory: Callable[[], IUnitOfWork],
            scheduler: TaskScheduler,
            executor: TaskExecutor,
            config: AutomationConfig,
            semantic_filter: Optional["WebhookSemanticFilter"] = None,
            routine_service_provider: Optional[Callable[[], Any]] = None,
            session_wake_service_provider: Optional[Callable[[], Any]] = None,
    ) -> None:
        self._uow_factory = uow_factory
        self._scheduler = scheduler
        self._executor = executor
        self._config = config
        # 组合根注入的惰性服务提供者(应用层不依赖 bootstrap,避免反向依赖)
        self._routine_service_provider = routine_service_provider
        self._session_wake_service_provider = session_wake_service_provider
        # Q4-C二级语义过滤(webhook_semantic_filter_enabled开启且构建成功时注入;
        # None恒放行,零行为变化)
        self._semantic_filter = semantic_filter
