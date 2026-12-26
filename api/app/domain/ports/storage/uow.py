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

"""Unit of Work 端口。

定义跨仓储的事务边界与生命周期。
"""
from abc import ABC, abstractmethod
from typing import TypeVar

from app.domain.files.repositories.file_repository import FileRepository
from app.domain.sessions.repositories.session_repository import SessionRepository
from app.domain.identity.repositories.user_repository import UserRepository
from app.domain.identity.repositories.identity_provider_repository import IdentityProviderRepository
from app.domain.identity.repositories.user_identity_repository import UserIdentityRepository
from app.domain.identity.repositories.user_contact_repository import UserContactRepository
from app.domain.identity.repositories.account_cleanup_repository import AccountCleanupRepository
from app.domain.identity.repositories.organization_repository import OrganizationRepository
from app.domain.identity.repositories.access_control_repository import AccessControlRepository
from app.domain.identity.repositories.authz_audit_repository import AuthzAuditRepository
from app.domain.subscription.repositories.subscription_repository import SubscriptionRepository
from app.domain.subscription.repositories.credit_repository import CreditRepository
from app.domain.automation.repositories.automation_repository import (
    ScheduledTaskRepository,
    TemplateTaskRepository,
    TaskExecutionRepository,
    RoutineRepository,
)
from app.domain.app_config.repositories.mcp_server_repository import MCPServerRepository
from app.domain.app_config.repositories.llm_model_repository import (
    LLMModelRepository,
    LLMUsageRepository,
)
from app.domain.a2a.repositories.a2a_server_repository import A2AServerRepository
from app.domain.admin.repositories.permission_repository import PermissionRepository
from app.domain.projects.repositories.project_repository import ProjectRepository
from app.domain.knowledge.repositories.knowledge_repository import KnowledgeRepository
from app.domain.drive.repositories.drive_repository import DriveRepository
from app.domain.memory.repositories.user_memory_repository import UserMemoryRepository
from app.domain.skills.repositories.skill_usage_repository import ISkillUsageRepository
from app.domain.skills.repositories.skill_catalog_repository import SkillCatalogRepository
from app.domain.desktop_release.repositories.desktop_release_repository import IDesktopReleaseRepository
from app.domain.admin.repositories.system_setting_repository import ISystemSettingRepository
from app.domain.agents.repositories.tool_audit_repository import ToolAuditRepository
from app.domain.bots.repositories.bot_repository import BotRepository
from app.domain.a2a.repositories.a2a_inbound_repository import A2AInboundRepository
from app.domain.sessions.repositories.session_queue_repository import SessionQueueRepository

T = TypeVar("T", bound="IUnitOfWork")


class IUnitOfWork(ABC):
    """Uow模式协议接口"""
    file: FileRepository
    session: SessionRepository
    user: UserRepository
    identity_provider: IdentityProviderRepository
    user_identity: UserIdentityRepository
    user_contact: UserContactRepository
    account_cleanup: AccountCleanupRepository
    organization: OrganizationRepository
    access_control: AccessControlRepository
    authz_audit: AuthzAuditRepository
    subscription: SubscriptionRepository
    credit: CreditRepository
    scheduled_task: ScheduledTaskRepository
    template_task: TemplateTaskRepository
    task_execution: TaskExecutionRepository
    routine: RoutineRepository
    mcp_server: MCPServerRepository
    llm_model: LLMModelRepository
    llm_usage: LLMUsageRepository
    a2a_server: A2AServerRepository
    permission: PermissionRepository
    project: ProjectRepository
    knowledge: KnowledgeRepository
    drive: DriveRepository
    user_memory: UserMemoryRepository
    skill_usage: ISkillUsageRepository
    skill_catalog: SkillCatalogRepository
    desktop_release: IDesktopReleaseRepository
    system_setting: ISystemSettingRepository
    tool_audit: ToolAuditRepository
    bot: BotRepository
    a2a_inbound: A2AInboundRepository
    session_queue: SessionQueueRepository

    @abstractmethod
    async def commit(self) -> None:
        """提交数据库数据持久化"""
        ...

    @abstractmethod
    async def rollback(self) -> None:
        """数据库回滚"""
        ...

    @abstractmethod
    async def __aenter__(self: T) -> T:
        """进入上下文管理器"""
        ...

    @abstractmethod
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """退出上下文管理器"""
        ...
