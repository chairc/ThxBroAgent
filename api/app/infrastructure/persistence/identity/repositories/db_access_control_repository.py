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

"""基于 Postgres 的角色与权限仓储实现（RBAC）。"""
import logging
import uuid
from typing import Dict, List, Optional

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.identity.models.permission import Permission
from app.domain.identity.models.role import Role, UserRoleAssignment, UserRoleGrant
from app.domain.identity.repositories.access_control_repository import AccessControlRepository
from app.infrastructure.persistence.identity.models.permission import PermissionModel
from app.infrastructure.persistence.identity.models.role import (
    RoleModel,
    RolePermissionModel,
    UserRoleModel,
)

logger = logging.getLogger(__name__)


class DBAccessControlRepository(AccessControlRepository):
    """角色与权限数据库仓储"""

    def __init__(self, db_session: AsyncSession) -> None:
        self.db_session = db_session

    async def list_permissions(self) -> List[Permission]:
        """查询全部权限码（按分类与编码排序）"""
        stmt = select(PermissionModel).order_by(
            PermissionModel.category.asc(), PermissionModel.code.asc(),
        )
        records = (await self.db_session.execute(stmt)).scalars().all()
        return [record.to_domain() for record in records]

    async def list_roles(
        self, org_id: Optional[str], include_system: bool = True,
    ) -> List[Role]:
        """查询角色

        Args:
            org_id: 组织 ID（空的角色为系统内置模板）
            include_system: 是否同时返回系统内置角色
        """
        if org_id is None:
            stmt = select(RoleModel).where(
                RoleModel.scope == "organization",
                RoleModel.org_id.is_(None),
            )
        elif include_system:
            stmt = select(RoleModel).where(
                RoleModel.scope == "organization",
                (RoleModel.org_id == org_id) | RoleModel.org_id.is_(None),
            )
        else:
            stmt = select(RoleModel).where(
                RoleModel.scope == "organization",
                RoleModel.org_id == org_id,
            )
        stmt = stmt.order_by(RoleModel.is_system.desc(), RoleModel.key.asc())

        records = (await self.db_session.execute(stmt)).scalars().all()
        permission_map = await self._permission_map([record.id for record in records])
        return [
            record.to_domain(permission_map.get(record.id, []))
            for record in records
        ]

    async def list_platform_roles(self) -> List[Role]:
        """查询平台角色（scope=platform，对应 users.role 的取值）"""
        stmt = (
            select(RoleModel)
            .where(RoleModel.scope == "platform")
            .order_by(RoleModel.key.asc())
        )
        records = (await self.db_session.execute(stmt)).scalars().all()
        permission_map = await self._permission_map([record.id for record in records])
        return [
            record.to_domain(permission_map.get(record.id, []))
            for record in records
        ]

    async def get_role(self, role_id: str) -> Optional[Role]:
        """按 ID 查询角色（含权限码）

        Args:
            role_id: 角色 ID
        """
        record = await self.db_session.get(RoleModel, role_id)
        if record is None:
            return None
        permission_map = await self._permission_map([record.id])
        return record.to_domain(permission_map.get(record.id, []))

    async def save_role(self, role: Role) -> None:
        """保存角色（不存在则新建，权限码全量覆盖）

        Args:
            role: 角色对象
        """
        record = await self.db_session.get(RoleModel, role.id)
        if record is None:
            self.db_session.add(RoleModel(
                id=role.id,
                org_id=role.org_id,
                key=role.key,
                name=role.name,
                description=role.description,
                is_system=role.is_system,
                scope=role.scope,
            ))
            # 显式落库: 角色权限行引用该角色, 依赖父行先存在
            await self.db_session.flush()
        else:
            record.key = role.key
            record.name = role.name
            record.description = role.description
            record.is_system = role.is_system
            record.scope = role.scope

        await self.db_session.execute(
            delete(RolePermissionModel).where(RolePermissionModel.role_id == role.id)
        )
        codes = sorted(set(role.permission_codes))
        if codes:
            self.db_session.add_all([
                RolePermissionModel(role_id=role.id, permission_code=code)
                for code in codes
            ])

    async def delete_role(self, role_id: str) -> None:
        """删除角色

        Args:
            role_id: 角色 ID
        """
        await self.db_session.execute(delete(RoleModel).where(RoleModel.id == role_id))

    async def set_user_roles(
        self, user_id: str, org_id: Optional[str],
        role_ids: List[str], granted_by: Optional[str] = None,
    ) -> None:
        """全量覆盖用户在指定作用域内的角色授予

        Args:
            user_id: 用户 ID
            org_id: 组织 ID（空 = 平台级）
            role_ids: 目标角色 ID 列表
            granted_by: 操作者 ID
        """
        scope = UserRoleModel.org_id.is_(None) if org_id is None else UserRoleModel.org_id == org_id
        await self.db_session.execute(
            delete(UserRoleModel).where(UserRoleModel.user_id == user_id, scope)
        )
        for role_id in sorted(set(role_ids)):
            self.db_session.add(UserRoleModel(
                id=str(uuid.uuid4()),
                user_id=user_id,
                role_id=role_id,
                org_id=org_id,
                granted_by=granted_by,
            ))

    async def list_user_assignments(self, user_id: str) -> List[UserRoleAssignment]:
        """查询用户全部角色授予（含角色详情）

        Args:
            user_id: 用户 ID
        """
        stmt = (
            select(UserRoleModel, RoleModel)
            .join(RoleModel, RoleModel.id == UserRoleModel.role_id)
            .where(UserRoleModel.user_id == user_id)
            .order_by(RoleModel.key.asc())
        )
        rows = (await self.db_session.execute(stmt)).all()
        permission_map = await self._permission_map([role.id for _grant, role in rows])
        return [
            UserRoleAssignment(
                role=role.to_domain(permission_map.get(role.id, [])),
                org_id=grant.org_id,
                granted_at=grant.granted_at,
            )
            for grant, role in rows
        ]

    async def list_grants_by_org(self, org_id: str) -> List[UserRoleGrant]:
        """查询组织内全部角色授予

        Args:
            org_id: 组织 ID
        """
        stmt = select(UserRoleModel).where(UserRoleModel.org_id == org_id)
        records = (await self.db_session.execute(stmt)).scalars().all()
        return [record.to_domain() for record in records]

    async def list_permission_codes_for_user(self, user_id: str) -> List[str]:
        """查询用户经由全部角色获得的权限码（去重排序）

        Args:
            user_id: 用户 ID
        """
        stmt = (
            select(RolePermissionModel.permission_code)
            .join(UserRoleModel, UserRoleModel.role_id == RolePermissionModel.role_id)
            .where(UserRoleModel.user_id == user_id)
            .distinct()
        )
        codes = (await self.db_session.execute(stmt)).scalars().all()
        return sorted(set(codes))

    async def count_role_assignments(self, role_id: str) -> int:
        """统计角色被授予次数

        Args:
            role_id: 角色 ID
        """
        stmt = select(func.count()).select_from(UserRoleModel).where(
            UserRoleModel.role_id == role_id,
        )
        return int((await self.db_session.execute(stmt)).scalar_one())

    async def list_role_holder_ids(self, role_id: str) -> List[str]:
        """查询持有指定角色的用户 ID（去重）

        Args:
            role_id: 角色 ID
        """
        stmt = select(UserRoleModel.user_id).where(
            UserRoleModel.role_id == role_id,
        ).distinct()
        return list((await self.db_session.execute(stmt)).scalars().all())

    async def list_assigned_role_ids(
        self, user_id: str, org_id: Optional[str],
    ) -> List[str]:
        """查询用户在指定作用域内已授予的角色 ID

        Args:
            user_id: 用户 ID
            org_id: 组织 ID（空 = 平台级）
        """
        scope = UserRoleModel.org_id.is_(None) if org_id is None else UserRoleModel.org_id == org_id
        stmt = select(UserRoleModel.role_id).where(
            UserRoleModel.user_id == user_id, scope,
        )
        return list((await self.db_session.execute(stmt)).scalars().all())

    async def _permission_map(self, role_ids: List[str]) -> Dict[str, List[str]]:
        """批量查询角色权限码

        Args:
            role_ids: 角色 ID 列表
        """
        unique_ids = sorted({role_id for role_id in role_ids if role_id})
        if not unique_ids:
            return {}
        stmt = (
            select(RolePermissionModel.role_id, RolePermissionModel.permission_code)
            .where(RolePermissionModel.role_id.in_(unique_ids))
        )
        rows = (await self.db_session.execute(stmt)).all()
        result: Dict[str, List[str]] = {}
        for role_id, code in rows:
            result.setdefault(role_id, []).append(code)
        for codes in result.values():
            codes.sort()
        return result
