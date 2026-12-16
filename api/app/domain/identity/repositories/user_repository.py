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

"""用户仓储端口。

抽象用户查询、创建、状态更新与凭据字段的持久化操作。
"""
from typing import Protocol, Optional, List, Sequence, Tuple

from app.domain.identity.models.user import User


class UserRepository(Protocol):
    """用户仓库协议"""

    async def save(self, user: User) -> None:
        """保存用户

        Args:
            user: 用户对象
        """
        ...
    async def get_by_id(self, user_id: str) -> Optional[User]:
        """按 ID 查询用户

        Args:
            user_id: 用户 ID
        """
        ...
    async def get_by_id_for_update(self, user_id: str) -> Optional[User]:
        """按 ID 加锁读取用户

        Args:
            user_id: 用户 ID
        """
        ...
    async def bump_authz_version(self, user_ids: Sequence[str]) -> None:
        """批量递增授权快照版本（与调用方同一事务生效）

        Args:
            user_ids: 目标用户 ID；空集合直接返回
        """
        ...
    async def get_by_username(self, username: str) -> Optional[User]:
        """按用户名查询用户

        Args:
            username: 用户名
        """
        ...
    async def get_by_phone(self, phone: str) -> Optional[User]:
        """按手机号查询用户

        Args:
            phone: 手机号
        """
        ...
    async def get_by_email(self, email: str) -> Optional[User]:
        """Find a user by a case-insensitive profile email."""
        ...
    async def get_by_sso_user_id(self, sso_user_id: str) -> Optional[User]:
        """按 SSO 用户 ID 查询用户

        Args:
            sso_user_id: 参数
        """
        ...
    async def get_all(self) -> List[User]:
        """查询全部用户
        """
        ...
    async def list_by_role(self, role: str, active_only: bool = False) -> List[User]:
        """按角色查询用户

        Args:
            role: 角色值
            active_only: 仅返回启用用户
        """
        ...
    async def list_pending_deletion(self) -> List[User]:
        """查询已受理注销且尚未清理的用户
        """
        ...
    async def count_active_super_admins(self) -> int:
        """统计启用中的超级管理员数量
        """
        ...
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
            role: 角色
            search: 关键词模糊匹配参数
            exact: 用户名或手机号精确匹配
        """
        ...
    async def delete_by_id(self, user_id: str) -> None:
        """按 ID 删除用户

        Args:
            user_id: 用户 ID
        """
        ...
