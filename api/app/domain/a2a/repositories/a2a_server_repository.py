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

"""A2A 服务配置仓储端口。

抽象 A2A 服务配置的读写、归属转移与归档，隔离数据库实现。
"""
from typing import Protocol, Optional, List, Tuple

from app.domain.app_config.models.app_config import (
    A2AServerConfig, A2AConfig, OwnedA2AServerEntry,
)


class A2AServerRepository(Protocol):
    """A2A服务配置仓库协议"""

    async def save(self, config: A2AServerConfig) -> None:
        """保存A2A 服务

        Args:
            config: 配置对象
        """
        ...
    async def get_by_id(self, server_id: str) -> Optional[A2AServerConfig]:
        """按 ID 查询A2A 服务

        Args:
            server_id: 服务 ID
        """
        ...
    async def get_all(self) -> List[A2AServerConfig]:
        """查询全部A2A 服务
        """
        ...
    async def delete_by_id(self, server_id: str) -> None:
        """按 ID 删除A2A 服务

        Args:
            server_id: 服务 ID
        """
        ...
    async def get_all_as_config(self) -> A2AConfig:
        """以配置形态读取A2A 服务
        """
        ...
    async def get_global_as_config(self) -> A2AConfig:
        """获取全局 AS 配置
        """
        ...
    async def get_by_owner(self, owner_user_id: str) -> List[A2AServerConfig]:
        """按归属查询A2A 服务

        Args:
            owner_user_id: 归属用户 ID
        """
        ...
    async def count_by_owner(self, owner_user_id: str) -> int:
        """按归属统计数量

        Args:
            owner_user_id: 归属用户 ID
        """
        ...
    async def transfer_owner(self, server_id: str, new_owner_user_id: str) -> bool:
        """转移资产归属

        Args:
            server_id: 服务 ID
            new_owner_user_id: 新归属用户 ID
        """
        ...
    async def archive_and_transfer_by_owner(
        self, owner_user_id: str, new_owner_user_id: str,
    ) -> int:
        """按归属归档并转移资产

        Args:
            owner_user_id: 归属用户 ID
            new_owner_user_id: 新归属用户 ID
        """
        ...
    async def count_by_owner_grouped(self) -> List[Tuple[str, int]]:
        """按归属分组统计数量
        """
        ...
    async def count_orphan_owner(self) -> int:
        """统计无归属记录数
        """
        ...
    async def list_orphan_owner_sample(
        self, limit: int = 20,
    ) -> List[Tuple[str, Optional[str]]]:
        """抽样列出无归属资产

        Args:
            limit: 返回数量上限
        """
        ...
    async def get_owned_paginated(
        self, offset: int, limit: int,
        search: Optional[str] = None,
        owner_user_id: Optional[str] = None,
    ) -> Tuple[List[OwnedA2AServerEntry], int]:
        """按归属分页查询A2A 服务

        Args:
            offset: 偏移量
            limit: 返回数量上限
            search: 参数
            owner_user_id: 归属用户 ID
        """
        ...