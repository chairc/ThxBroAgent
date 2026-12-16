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

"""组织仓储端口。

抽象组织与成员身份的分页查询、写入与成员关系维护。
"""
from typing import List, Optional, Protocol, Tuple

from app.domain.identity.models.organization import Organization, OrganizationMember


class OrganizationRepository(Protocol):
    """组织仓储协议"""

    async def save(self, organization: Organization) -> None:
        """保存组织（不存在则新建）

        Args:
            organization: 组织对象
        """
        ...

    async def get_by_id(self, org_id: str) -> Optional[Organization]:
        """按 ID 查询组织

        Args:
            org_id: 组织 ID
        """
        ...

    async def get_by_slug(self, slug: str) -> Optional[Organization]:
        """按 slug 查询组织

        Args:
            slug: 组织唯一标识
        """
        ...

    async def list_paginated(
        self, offset: int, limit: int,
        search: Optional[str] = None, status: Optional[str] = None,
    ) -> Tuple[List[Organization], int]:
        """分页查询组织

        Args:
            offset: 偏移量
            limit: 返回数量上限
            search: 名称或 slug 关键词
            status: 组织状态筛选
        """
        ...

    async def delete(self, org_id: str) -> bool:
        """删除组织（成员/组织角色/授权由数据库级联清理）

        Args:
            org_id: 组织 ID

        Returns:
            是否删除了组织；组织不存在时返回 False
        """
        ...

    async def list_by_user(self, user_id: str) -> List[Organization]:
        """查询用户所属组织

        Args:
            user_id: 用户 ID
        """
        ...

    async def list_members(self, org_id: str) -> List[OrganizationMember]:
        """查询组织成员

        Args:
            org_id: 组织 ID
        """
        ...

    async def get_member(self, org_id: str, user_id: str) -> Optional[OrganizationMember]:
        """查询单个成员关系

        Args:
            org_id: 组织 ID
            user_id: 用户 ID
        """
        ...

    async def add_member(self, member: OrganizationMember) -> None:
        """新增成员关系

        Args:
            member: 成员对象
        """
        ...

    async def remove_member(self, org_id: str, user_id: str) -> None:
        """移除成员关系

        Args:
            org_id: 组织 ID
            user_id: 用户 ID
        """
        ...

    async def count_members(self, org_id: str) -> int:
        """统计组织成员数

        Args:
            org_id: 组织 ID
        """
        ...

    async def count_members_by_org_ids(self, org_ids: List[str]) -> dict[str, int]:
        """批量统计组织成员数

        Args:
            org_ids: 组织 ID 列表
        """
        ...

    async def count_members_by_user_ids(self, user_ids: List[str]) -> dict[str, int]:
        """批量统计用户所属组织数

        Args:
            user_ids: 用户 ID 列表
        """
        ...

    async def count_by_status(self, status: str) -> int:
        """按状态统计组织数

        Args:
            status: 组织状态
        """
        ...
