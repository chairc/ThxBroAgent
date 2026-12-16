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

"""项目应用服务: 项目CRUD + 会话归属(把对话移入/移出项目)

分层约定:
- 路由层仅做参数/权限编排, 业务规则(归属校验/解绑语义)在本服务内实现
- 所有写操作通过 uow_factory 创建独立工作单元(不持有共享会话, 避免并发覆盖)
- 会话归属变更后通知会话列表SSE刷新(签名含project_id, 前端据此重新分组)
"""
import logging
from typing import Awaitable, Callable, List, Optional

from app.application.errors.exceptions import BadRequestError, NotFoundError
from app.domain.projects.models.project import Project
from app.domain.ports.storage.uow import IUnitOfWork
from app.core.i18n import localized

logger = logging.getLogger(__name__)

# 会话列表刷新通知(由装配层注入基础设施实现,应用层不直接依赖缓存模块)
SessionListNotifier = Callable[[str], Awaitable[None]]


class ProjectService:
    """项目服务"""

    def __init__(
            self,
            uow_factory: Callable[[], IUnitOfWork],
            session_list_notifier: Optional[SessionListNotifier] = None,
    ) -> None:
        """构造函数，完成项目服务初始化"""
        self._uow_factory = uow_factory
        self._session_list_notifier = session_list_notifier

    async def _notify_session_list(self, user_id: str) -> None:
        """通知会话列表刷新(未注入通知器时静默跳过)"""
        if self._session_list_notifier is None:
            return
        await self._session_list_notifier(user_id)

    async def create_project(self, user_id: str, name: str, description: str = "") -> Project:
        """创建项目

        Args:
            user_id: 用户 ID
            name: 名称
            description: 描述
        """
        project = Project(user_id=user_id, name=name, description=description)
        async with self._uow_factory() as uow:
            await uow.project.save(project)
        logger.info(f"user[{user_id}] project created: {project.id}")
        return project

    async def list_projects(self, user_id: str) -> List[Project]:
        """获取当前用户的所有项目(按创建时间倒序)

        Args:
            user_id: 用户 ID
        """
        async with self._uow_factory() as uow:
            return await uow.project.get_by_user(user_id)

    async def rename_project(self, user_id: str, project_id: str, name: str) -> Project:
        """重命名项目

        Args:
            user_id: 用户 ID
            project_id: 项目 ID
            name: 名称
        """
        async with self._uow_factory() as uow:
            project = await self._get_owned_project(uow, user_id, project_id)
            project.name = name
            await uow.project.save(project)
        return project

    async def delete_project(self, user_id: str, project_id: str) -> None:
        """删除项目(仅解绑会话归属, 不删除会话)

        会话是用户的历史资产, 删除项目不应导致对话丢失;
        故先清空该项目下所有会话的project_id, 再删除项目记录。

        Args:
            user_id: 用户 ID
            project_id: 项目 ID
        """
        async with self._uow_factory() as uow:
            await self._get_owned_project(uow, user_id, project_id)
            detached = await uow.session.remove_project_from_sessions(project_id)
            await uow.project.delete_by_id(project_id)
        logger.info(f"user[{user_id}] deleted project[{project_id}], detached sessions={detached}")
        # 归属变化影响会话列表分组展示, 通知前端刷新
        await self._notify_session_list(user_id)

    async def assign_session(
            self, user_id: str, session_id: str, project_id: Optional[str],
    ) -> None:
        """把对话(会话)移入指定项目; project_id为None表示移出项目

        Args:
            user_id: 当前用户id
            session_id: 会话id
            project_id: 目标项目id(None=移出项目)

        Raises:
            NotFoundError: 会话或项目不存在
            BadRequestError: 会话/项目不属于当前用户
        """
        async with self._uow_factory() as uow:
            session = await uow.session.get_by_id(session_id)
            if not session:
                raise NotFoundError(localized("Session [{session_id}] not found, please verify and try again", session_id=session_id))
            if session.user_id and session.user_id != user_id:
                raise BadRequestError("You cannot operate on this session")
            if project_id is not None:
                await self._get_owned_project(uow, user_id, project_id)
            await uow.session.update_project_id(session_id, project_id)
        logger.info(f"user[{user_id}]'s session[{session_id}] reassigned to project[{project_id}]")
        # 分组变更通知前端刷新会话列表
        await self._notify_session_list(session.user_id or user_id)

    @staticmethod
    async def _get_owned_project(uow: IUnitOfWork, user_id: str, project_id: str) -> Project:
        """在写事务内校验并锁定目标，防止在归属更新前被删除"""
        project = await uow.project.get_by_id(project_id, for_update=True)
        if not project:
            raise NotFoundError(localized("Project [{project_id}] not found, please verify and try again", project_id=project_id))
        if project.user_id != user_id:
            raise BadRequestError("You cannot operate on this project")
        return project