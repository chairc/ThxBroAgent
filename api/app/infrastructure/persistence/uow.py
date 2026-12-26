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

"""Unit of Work DB 实现。

按请求创建独立会话与事务，聚合各业务域仓储。
"""
import asyncio
import logging
from typing import Optional

from sqlalchemy.ext.asyncio import async_sessionmaker, AsyncSession

from app.domain.ports.storage.uow import IUnitOfWork
from app.domain.identity.repositories.account_cleanup_repository import DeletedSessionAssets
from app.infrastructure.persistence.files.repositories.db_file_repository import DBFileRepository
from app.infrastructure.persistence.sessions.repositories.db_session_repository import DBSessionRepository
from app.infrastructure.persistence.identity.repositories.db_user_repository import DBUserRepository
from app.infrastructure.persistence.identity.repositories.db_identity_provider_repository import DBIdentityProviderRepository
from app.infrastructure.persistence.identity.repositories.db_user_identity_repository import DBUserIdentityRepository
from app.infrastructure.persistence.identity.repositories.db_user_contact_repository import DBUserContactRepository
from app.infrastructure.persistence.identity.repositories.db_account_cleanup_repository import DBAccountCleanupRepository
from app.infrastructure.persistence.identity.repositories.db_organization_repository import DBOrganizationRepository
from app.infrastructure.persistence.identity.repositories.db_access_control_repository import DBAccessControlRepository
from app.infrastructure.persistence.identity.repositories.db_authz_audit_repository import DBAuthzAuditRepository
from app.infrastructure.persistence.subscription.repositories.db_subscription_repository import DBSubscriptionRepository
from app.infrastructure.persistence.subscription.repositories.db_credit_repository import DBCreditRepository
from app.infrastructure.persistence.automation.repositories.db_scheduled_task_repository import DBScheduledTaskRepository
from app.infrastructure.persistence.automation.repositories.db_template_task_repository import DBTemplateTaskRepository
from app.infrastructure.persistence.automation.repositories.db_task_execution_repository import DBTaskExecutionRepository
from app.infrastructure.persistence.automation.repositories.db_routine_repository import DBRoutineRepository
from app.infrastructure.persistence.app_config.repositories.db_mcp_server_repository import DBMCPServerRepository
from app.infrastructure.persistence.app_config.repositories.db_llm_model_repository import (
    DBLLMModelRepository,
    DBLLMUsageRepository,
)
from app.infrastructure.persistence.a2a.repositories.db_a2a_server_repository import DBA2AServerRepository
from app.infrastructure.persistence.admin.repositories.db_permission_repository import DBPermissionRepository
from app.infrastructure.persistence.projects.repositories.db_project_repository import DBProjectRepository
from app.infrastructure.persistence.knowledge.repositories.db_knowledge_repository import DBKnowledgeRepository
from app.infrastructure.persistence.drive.repositories.db_drive_repository import DBDriveRepository
from app.infrastructure.persistence.memory.repositories.db_user_memory_repository import DBUserMemoryRepository
from app.infrastructure.persistence.skills.repositories.db_skill_usage_repository import DBSkillUsageRepository
from app.infrastructure.persistence.skills.repositories.db_skill_catalog_repository import DBSkillCatalogRepository
from app.infrastructure.persistence.desktop_release.repositories.db_desktop_release_repository import DBDesktopReleaseRepository
from app.infrastructure.persistence.admin.repositories.db_system_setting_repository import DBSystemSettingRepository
from app.infrastructure.persistence.agents.repositories.db_tool_audit_repository import DBToolAuditRepository
from app.infrastructure.persistence.bots.repositories.db_bot_repository import DBBotRepository
from app.infrastructure.persistence.a2a.repositories.db_a2a_inbound_repository import DBA2AInboundRepository
from app.infrastructure.persistence.sessions.repositories.db_session_queue_repository import DBSessionQueueRepository

logger = logging.getLogger(__name__)


class DBUnitOfWork(IUnitOfWork):
    """基于Postgres数据库的UoW实例"""

    def __init__(
        self, session_factory: async_sessionmaker[AsyncSession], deleted_assets: Optional[DeletedSessionAssets] = None,
    ) -> None:
        """构造函数，完成UoW类初始化"""
        self.session_factory = session_factory
        self._deleted_assets = deleted_assets
        self.db_session: Optional[AsyncSession] = None

    async def commit(self) -> None:
        """提交数据库持久化"""
        await self.db_session.commit()

    async def rollback(self) -> None:
        """数据库回退操作"""
        await self.db_session.rollback()

    async def __aenter__(self) -> "DBUnitOfWork":
        """进入UoW操作上下文管理器的逻辑"""
        # 1.为每个上下文开启一个新的会话
        self.db_session = self.session_factory()

        # 2.初始化所有数据库仓库
        self.file = DBFileRepository(db_session=self.db_session)
        self.session = DBSessionRepository(db_session=self.db_session, deleted_assets=self._deleted_assets)
        self.user = DBUserRepository(db_session=self.db_session)
        self.identity_provider = DBIdentityProviderRepository(db_session=self.db_session)
        self.user_identity = DBUserIdentityRepository(db_session=self.db_session)
        self.user_contact = DBUserContactRepository(db_session=self.db_session)
        self.account_cleanup = DBAccountCleanupRepository(db_session=self.db_session)
        self.organization = DBOrganizationRepository(db_session=self.db_session)
        self.access_control = DBAccessControlRepository(db_session=self.db_session)
        self.authz_audit = DBAuthzAuditRepository(db_session=self.db_session)
        self.subscription = DBSubscriptionRepository(db_session=self.db_session)
        self.credit = DBCreditRepository(db_session=self.db_session)
        self.scheduled_task = DBScheduledTaskRepository(db_session=self.db_session)
        self.template_task = DBTemplateTaskRepository(db_session=self.db_session)
        self.task_execution = DBTaskExecutionRepository(db_session=self.db_session)
        self.routine = DBRoutineRepository(db_session=self.db_session)
        self.mcp_server = DBMCPServerRepository(db_session=self.db_session)
        self.llm_model = DBLLMModelRepository(db_session=self.db_session)
        self.llm_usage = DBLLMUsageRepository(db_session=self.db_session)
        self.a2a_server = DBA2AServerRepository(db_session=self.db_session)
        self.permission = DBPermissionRepository(db_session=self.db_session)
        self.project = DBProjectRepository(db_session=self.db_session)
        self.knowledge = DBKnowledgeRepository(db_session=self.db_session)
        self.drive = DBDriveRepository(db_session=self.db_session)
        self.user_memory = DBUserMemoryRepository(db_session=self.db_session)
        self.skill_usage = DBSkillUsageRepository(db_session=self.db_session)
        self.skill_catalog = DBSkillCatalogRepository(db_session=self.db_session)
        self.desktop_release = DBDesktopReleaseRepository(db_session=self.db_session)
        self.system_setting = DBSystemSettingRepository(db_session=self.db_session)
        self.tool_audit = DBToolAuditRepository(db_session=self.db_session)
        self.bot = DBBotRepository(db_session=self.db_session)
        self.a2a_inbound = DBA2AInboundRepository(db_session=self.db_session)
        self.session_queue = DBSessionQueueRepository(db_session=self.db_session)

        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """退出上下文时执行的逻辑，如果出现异常则回滚，否则提交

        当SSE客户端断开连接时，sse_starlette的cancel scope会取消所有await操作，
        包括此处的commit/rollback/close。如果不妥善处理CancelledError，
        会导致连接池中的连接处于异常状态，影响后续使用该池的其他任务。
        """
        try:
            if exc_type:
                await self.rollback()
            else:
                await self.commit()
        except asyncio.CancelledError:
            # SSE断连等场景下cancel scope取消了commit/rollback操作，
            # 记录警告但不让异常传播，避免后续close操作也被跳过
            logger.warning("UoW commit/rollback cancelled (client likely disconnected)")
        except Exception as e:
            logger.warning(f"UoW commit/rollback failed: {e}")
            if exc_type is None:
                # 提交失败不得静默返回成功，向上抛出由接口层返回错误
                raise
        finally:
            try:
                await self.db_session.close()
            except asyncio.CancelledError:
                logger.warning("UoW database session close cancelled (client likely disconnected)")
            except Exception as e:
                logger.warning(f"UoW database session close failed: {e}")
