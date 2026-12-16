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

"""用户仓库PostgreSQL实现"""
import logging
from typing import Optional, List, Sequence, Tuple

from sqlalchemy import select, func, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError

from app.domain.errors import ConflictError
from app.domain.identity.models.user import User
from app.infrastructure.persistence.identity.models.user import UserModel
from app.infrastructure.persistence.admin.models.permission import (
    UserMcpPermissionModel,
    UserA2aPermissionModel,
)

logger = logging.getLogger(__name__)


class DBUserRepository:
    """基于PostgreSQL的用户仓库实现"""

    def __init__(self, db_session: AsyncSession) -> None:
        self._session = db_session

    async def save(self, user: User) -> None:
        """保存用户

        Args:
            user: 参数
        """
        stmt = select(UserModel).where(UserModel.id == user.id)
        result = await self._session.execute(stmt)
        existing = result.scalar_one_or_none()

        if existing:
            existing.username = user.username
            existing.phone = user.phone
            existing.hashed_password = user.hashed_password or ""
            existing.role = user.role.value if not isinstance(user.role, str) else user.role
            existing.is_active = user.is_active
            existing.auth_version = user.auth_version
            existing.deletion_requested_at = user.deletion_requested_at
            existing.deletion_due_at = user.deletion_due_at
            existing.deletion_original_active = user.deletion_original_active
            existing.deletion_cleanup_claimed_at = user.deletion_cleanup_claimed_at
            existing.deletion_cleanup_attempts = user.deletion_cleanup_attempts
            existing.sso_user_id = user.sso_user_id
            existing.display_name = user.display_name
            existing.avatar = user.avatar
            existing.email = user.email
            existing.assistant_style = user.assistant_style or {}
            existing.active_org_id = user.active_org_id
            existing.updated_at = user.updated_at
        else:
            self._session.add(UserModel.from_domain(user))
        try:
            await self._session.flush()
        except IntegrityError:
            raise ConflictError("Unable to save user due to conflicting account details") from None

    async def get_by_id(self, user_id: str) -> Optional[User]:
        """按 ID 查询用户

        Args:
            user_id: 用户 ID
        """
        stmt = select(UserModel).where(UserModel.id == user_id)
        result = await self._session.execute(stmt)
        user_model = result.scalar_one_or_none()
        return user_model.to_domain() if user_model else None

    async def bump_authz_version(self, user_ids: Sequence[str]) -> None:
        """批量递增授权快照版本

        Args:
            user_ids: 目标用户 ID；空集合直接返回
        """
        unique_ids = sorted({user_id for user_id in user_ids if user_id})
        if not unique_ids:
            return
        await self._session.execute(
            update(UserModel)
            .where(UserModel.id.in_(unique_ids))
            .values(authz_version=UserModel.authz_version + 1)
            .execution_options(synchronize_session=False),
        )

    async def get_by_username(self, username: str) -> Optional[User]:
        """按用户名查询用户

        Args:
            username: 参数
        """
        stmt = select(UserModel).where(UserModel.username == username)
        result = await self._session.execute(stmt)
        user_model = result.scalar_one_or_none()
        return user_model.to_domain() if user_model else None

    async def get_by_phone(self, phone: str) -> Optional[User]:
        """按手机号查询用户

        Args:
            phone: 参数
        """
        stmt = select(UserModel).where(UserModel.phone == phone)
        result = await self._session.execute(stmt)
        user_model = result.scalar_one_or_none()
        return user_model.to_domain() if user_model else None

    async def get_by_email(self, email: str) -> Optional[User]:
        """Look up a profile email case-insensitively."""
        stmt = select(UserModel).where(func.lower(UserModel.email) == email.strip().casefold())
        result = await self._session.execute(stmt)
        user_model = result.scalar_one_or_none()
        return user_model.to_domain() if user_model else None

    async def get_by_sso_user_id(self, sso_user_id: str) -> Optional[User]:
        """按 SSO 用户 ID 查询用户

        Args:
            sso_user_id: 参数
        """
        stmt = select(UserModel).where(UserModel.sso_user_id == sso_user_id)
        result = await self._session.execute(stmt)
        user_model = result.scalar_one_or_none()
        return user_model.to_domain() if user_model else None

    async def get_all(self) -> List[User]:
        """查询全部用户
        """
        stmt = select(UserModel).order_by(UserModel.created_at.desc())
        result = await self._session.execute(stmt)
        return [m.to_domain() for m in result.scalars().all()]

    async def get_all_paginated(
        self, offset: int, limit: int,
        mcp_server: Optional[str] = None,
        a2a_server: Optional[str] = None,
        role: Optional[str] = None,
        search: Optional[str] = None,
        exact: Optional[str] = None,
    ) -> Tuple[List[User], int]:
        """分页查询用户

        Args:
            offset: 偏移量
            limit: 返回数量上限
            mcp_server: 参数
            a2a_server: 参数
            role: 参数
            search: 关键词模糊匹配参数
            exact: 用户名或手机号精确匹配
        """
        stmt = select(UserModel)
        count_stmt = select(func.count()).select_from(UserModel)

        # 按MCP服务名筛选(EXISTS子查询)
        if mcp_server:
            mcp_exists = (
                select(UserMcpPermissionModel.user_id)
                .where(
                    UserMcpPermissionModel.user_id == UserModel.id,
                    UserMcpPermissionModel.mcp_server_name == mcp_server,
                )
                .exists()
            )
            stmt = stmt.where(mcp_exists)
            count_stmt = count_stmt.where(mcp_exists)

        # 按A2A服务ID筛选(EXISTS子查询)
        if a2a_server:
            a2a_exists = (
                select(UserA2aPermissionModel.user_id)
                .where(
                    UserA2aPermissionModel.user_id == UserModel.id,
                    UserA2aPermissionModel.a2a_server_id == a2a_server,
                )
                .exists()
            )
            stmt = stmt.where(a2a_exists)
            count_stmt = count_stmt.where(a2a_exists)

        # 按角色筛选(精确匹配)
        if role:
            stmt = stmt.where(UserModel.role == role)
            count_stmt = count_stmt.where(UserModel.role == role)

        # 按关键词模糊搜索(用户名/手机号/显示名)
        if search:
            pattern = f"%{search}%"
            search_filter = (
                UserModel.username.ilike(pattern) |
                UserModel.phone.ilike(pattern) |
                UserModel.display_name.ilike(pattern)
            )
            stmt = stmt.where(search_filter)
            count_stmt = count_stmt.where(search_filter)

        # 按用户名或手机号精确匹配
        if exact:
            exact_filter = (
                (UserModel.username == exact) |
                (UserModel.phone == exact)
            )
            stmt = stmt.where(exact_filter)
            count_stmt = count_stmt.where(exact_filter)

        total = (await self._session.execute(count_stmt)).scalar() or 0

        stmt = stmt.order_by(UserModel.created_at.desc()).offset(offset).limit(limit)
        result = await self._session.execute(stmt)
        users = [m.to_domain() for m in result.scalars().all()]
        return users, total

    async def list_by_role(self, role: str, active_only: bool = False) -> List[User]:
        """按角色查询用户

        Args:
            role: 角色值
            active_only: 仅返回启用用户
        """
        stmt = select(UserModel).where(UserModel.role == role)
        if active_only:
            stmt = stmt.where(UserModel.is_active.is_(True))
        stmt = stmt.order_by(UserModel.created_at.asc())
        result = await self._session.execute(stmt)
        return [m.to_domain() for m in result.scalars().all()]

    async def list_pending_deletion(self) -> List[User]:
        """查询已受理注销且尚未完成物理清理的用户"""
        stmt = (
            select(UserModel)
            .where(UserModel.deletion_due_at.is_not(None))
            .order_by(UserModel.deletion_due_at.asc())
        )
        result = await self._session.execute(stmt)
        return [m.to_domain() for m in result.scalars().all()]

    async def count_active_super_admins(self) -> int:
        """统计启用中的超级管理员数量"""
        stmt = select(func.count()).select_from(UserModel).where(
            UserModel.role == "super_admin",
            UserModel.is_active.is_(True),
        )
        return (await self._session.execute(stmt)).scalar() or 0

    async def get_by_id_for_update(self, user_id: str) -> Optional[User]:
        """按 ID 加锁读取用户

        Args:
            user_id: 用户 ID
        """
        stmt = select(UserModel).where(UserModel.id == user_id).with_for_update()
        result = await self._session.execute(stmt)
        user_model = result.scalar_one_or_none()
        return user_model.to_domain() if user_model else None

    async def delete_by_id(self, user_id: str) -> None:
        """按 ID 删除用户

        Args:
            user_id: 用户 ID
        """
        stmt = select(UserModel).where(UserModel.id == user_id)
        result = await self._session.execute(stmt)
        user_model = result.scalar_one_or_none()
        if user_model:
            await self._session.delete(user_model)
            await self._session.flush()
