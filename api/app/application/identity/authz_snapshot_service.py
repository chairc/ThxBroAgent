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

"""授权权限快照解析（cache-aside）。

未开启 `AUTHZ_REDIS_CACHE_ENABLED` 时与改造前一致：每次直接读取角色授予、
平台角色并计算作用域权限码；开启后先读版本化快照，未命中再回源并写入。
Redis 异常由缓存适配器吞掉，最终仍回源数据库；数据库异常向上抛出，由
调用方按 fail-closed 返回 503。
"""
from typing import List, Optional

from app.core.features import is_authz_redis_cache_enabled
from app.core.metrics.authz import AUTHZ_PERMISSION_RESOLVE
from app.domain.identity.models.user import User
from app.domain.identity.services.access_resolver import (
    resolve_platform_user_permission_codes,
    resolve_scoped_permission_codes,
)
from app.domain.ports.storage.authz_snapshot_cache import AuthzSnapshotCache
from app.domain.ports.storage.uow import IUnitOfWork


class AuthzSnapshotService:
    """按作用域解析用户有效权限码"""

    def __init__(self, cache: Optional[AuthzSnapshotCache] = None) -> None:
        """构造函数

        Args:
            cache: 权限快照缓存；未装配时始终回源数据库
        """
        self._cache = cache

    async def resolve_scoped_codes(
            self,
            *,
            uow: IUnitOfWork,
            user: User,
            scope: str,
            org_id: Optional[str],
    ) -> List[str]:
        """解析用户在指定作用域内的权限码

        Args:
            uow: 当前请求的工作单元
            user: 当前用户（含授权快照版本）
            scope: 作用域（platform / organization）
            org_id: 组织 ID；平台作用域为 None

        Returns:
            去重并按字典序排序的权限码列表
        """
        cache = self._cache if is_authz_redis_cache_enabled() else None
        if cache is not None:
            cached = await cache.get(
                user_id=user.id,
                authz_version=user.authz_version,
                scope=scope,
                org_id=org_id,
            )
            if cached is not None:
                AUTHZ_PERMISSION_RESOLVE.labels(source="cache").inc()
                return cached
        codes = await self._load_scoped_codes(
            uow=uow, user=user, scope=scope, org_id=org_id,
        )
        AUTHZ_PERMISSION_RESOLVE.labels(source="database").inc()
        if cache is not None:
            await cache.set(
                user_id=user.id,
                authz_version=user.authz_version,
                scope=scope,
                org_id=org_id,
                codes=codes,
            )
        return codes

    @staticmethod
    async def _load_scoped_codes(
            *,
            uow: IUnitOfWork,
            user: User,
            scope: str,
            org_id: Optional[str],
    ) -> List[str]:
        """从数据库读取授予并计算作用域权限码

        Args:
            uow: 当前请求的工作单元
            user: 当前用户
            scope: 作用域（platform / organization）
            org_id: 组织 ID；平台作用域为 None
        """
        assignments = await uow.access_control.list_user_assignments(user.id)
        platform_roles = await uow.access_control.list_platform_roles()
        platform_role_codes = next(
            (role.permission_codes for role in platform_roles if role.key == user.role.value),
            [],
        )
        platform_user_codes = resolve_platform_user_permission_codes(platform_roles)
        return resolve_scoped_permission_codes(
            platform_role=user.role.value,
            platform_role_codes=platform_role_codes,
            assignments=assignments,
            org_id=org_id,
            scope=scope,
            platform_user_codes=platform_user_codes,
        )
