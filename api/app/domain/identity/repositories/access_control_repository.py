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

"""角色与权限仓储端口（RBAC）。

与 `domain/admin/repositories/permission_repository.py` 的区别：
后者管理"MCP/A2A 平台服务授权关系"（资源维度），本端口管理
"角色 → 权限码"与"用户 → 角色"（动作维度），两者不可混用。
"""
from typing import List, Optional, Protocol

from app.domain.identity.models.permission import Permission
from app.domain.identity.models.role import Role, UserRoleAssignment, UserRoleGrant


class AccessControlRepository(Protocol):
    """角色与权限仓储协议"""

    async def list_permissions(self) -> List[Permission]:
        """查询全部权限码（按分类与编码排序）"""
        ...

    async def list_roles(
        self, org_id: Optional[str], include_system: bool = True,
    ) -> List[Role]:
        """查询组织角色（系统模板 + 指定组织）

        Args:
            org_id: 组织 ID（空的角色为系统内置模板）
            include_system: 是否同时返回系统内置角色
        """
        ...

    async def list_platform_roles(self) -> List[Role]:
        """查询平台角色（scope=platform，对应 users.role 的取值）"""
        ...

    async def get_role(self, role_id: str) -> Optional[Role]:
        """按 ID 查询角色（含权限码）

        Args:
            role_id: 角色 ID
        """
        ...

    async def save_role(self, role: Role) -> None:
        """保存角色（不存在则新建，权限码全量覆盖）

        Args:
            role: 角色对象
        """
        ...

    async def delete_role(self, role_id: str) -> None:
        """删除角色

        Args:
            role_id: 角色 ID
        """
        ...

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
        ...

    async def list_user_assignments(self, user_id: str) -> List[UserRoleAssignment]:
        """查询用户全部角色授予（含角色详情）

        Args:
            user_id: 用户 ID
        """
        ...

    async def list_grants_by_org(self, org_id: str) -> List[UserRoleGrant]:
        """查询组织内全部角色授予

        Args:
            org_id: 组织 ID
        """
        ...

    async def list_permission_codes_for_user(self, user_id: str) -> List[str]:
        """查询用户经由全部角色获得的权限码（去重排序）

        Args:
            user_id: 用户 ID
        """
        ...

    async def count_role_assignments(self, role_id: str) -> int:
        """统计角色被授予次数

        Args:
            role_id: 角色 ID
        """
        ...

    async def list_role_holder_ids(self, role_id: str) -> List[str]:
        """查询持有指定角色的用户 ID（去重）

        Args:
            role_id: 角色 ID
        """
        ...

    async def list_assigned_role_ids(
        self, user_id: str, org_id: Optional[str],
    ) -> List[str]:
        """查询用户在指定作用域内已授予的角色 ID

        Args:
            user_id: 用户 ID
            org_id: 组织 ID（空 = 平台级）
        """
        ...
