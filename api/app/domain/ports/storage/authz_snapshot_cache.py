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

"""授权权限快照缓存端口。

按「用户 + 授权版本 + 作用域 + 组织」缓存排序后的权限码列表；
实现见 `infrastructure.storage.authz_snapshot_cache`。
"""
from typing import List, Optional, Protocol, runtime_checkable


@runtime_checkable
class AuthzSnapshotCache(Protocol):
    """权限快照缓存抽象；Redis 异常由实现吞掉并按未命中处理"""

    async def get(
            self,
            *,
            user_id: str,
            authz_version: int,
            scope: str,
            org_id: Optional[str],
    ) -> Optional[List[str]]:
        """读取权限快照

        Args:
            user_id: 用户 ID
            authz_version: 授权快照版本（随角色 / 授予 / 成员变更递增）
            scope: 作用域（platform / organization）
            org_id: 组织 ID；平台作用域为 None

        Returns:
            命中返回排序后的权限码列表，未命中返回 None
        """
        ...

    async def set(
            self,
            *,
            user_id: str,
            authz_version: int,
            scope: str,
            org_id: Optional[str],
            codes: List[str],
    ) -> None:
        """写入权限快照

        Args:
            user_id: 用户 ID
            authz_version: 授权快照版本
            scope: 作用域（platform / organization）
            org_id: 组织 ID；平台作用域为 None
            codes: 排序后的权限码列表
        """
        ...
