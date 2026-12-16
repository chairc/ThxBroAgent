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

"""授权权限快照 Redis 缓存。

键按授权版本版本化：角色 / 授予 / 成员变更递增 `users.authz_version` 后旧键
自然失效，孤儿键由 30 秒 TTL 兜底。Redis 读写异常一律按未命中处理并回源
数据库，不阻断鉴权主流程。
"""
import json
import logging
from typing import List, Optional

from app.core.metrics.authz import AUTHZ_SNAPSHOT_CACHE
from app.domain.ports.storage.authz_snapshot_cache import AuthzSnapshotCache
from app.infrastructure.storage.redis import get_redis

logger = logging.getLogger(__name__)

_KEY_PREFIX = "authz:v1"
_TTL_SECONDS = 30
# 同一故障只在进程内告警一次，避免 Redis 断连时按请求刷屏
_warned_operations: set[str] = set()


def build_authz_snapshot_key(
        *,
        user_id: str,
        authz_version: int,
        scope: str,
        org_id: Optional[str],
) -> str:
    """构造权限快照缓存键

    Args:
        user_id: 用户 ID
        authz_version: 授权快照版本
        scope: 作用域（platform / organization）
        org_id: 组织 ID；平台作用域为 None

    Returns:
        形如 `authz:v1:{user_id}:v{version}:{scope}:{org_id|none}` 的键
    """
    return f"{_KEY_PREFIX}:{user_id}:v{authz_version}:{scope}:{org_id or 'none'}"


def _warn_once(operation: str, error: Exception) -> None:
    """按操作类型在进程内只告警一次

    Args:
        operation: 操作名（read / write）
        error: 捕获到的异常
    """
    if operation in _warned_operations:
        return
    _warned_operations.add(operation)
    logger.warning(
        "authz snapshot cache %s failed, falling back to database: %s",
        operation,
        error,
    )


class RedisAuthzSnapshotCache(AuthzSnapshotCache):
    """基于 Redis 的权限快照缓存实现"""

    async def get(
            self,
            *,
            user_id: str,
            authz_version: int,
            scope: str,
            org_id: Optional[str],
    ) -> Optional[List[str]]:
        """读取权限快照；Redis 异常或数据非法时返回 None

        Args:
            user_id: 用户 ID
            authz_version: 授权快照版本
            scope: 作用域（platform / organization）
            org_id: 组织 ID；平台作用域为 None
        """
        key = build_authz_snapshot_key(
            user_id=user_id,
            authz_version=authz_version,
            scope=scope,
            org_id=org_id,
        )
        try:
            raw = await get_redis().client.get(key)
        except Exception as exc:
            AUTHZ_SNAPSHOT_CACHE.labels(result="read_error").inc()
            _warn_once("read", exc)
            return None
        if raw is None:
            AUTHZ_SNAPSHOT_CACHE.labels(result="miss").inc()
            return None
        try:
            data = json.loads(raw)
        except (TypeError, ValueError) as exc:
            AUTHZ_SNAPSHOT_CACHE.labels(result="read_error").inc()
            _warn_once("read", exc)
            return None
        if not isinstance(data, list):
            AUTHZ_SNAPSHOT_CACHE.labels(result="read_error").inc()
            return None
        AUTHZ_SNAPSHOT_CACHE.labels(result="hit").inc()
        return [str(item) for item in data]

    async def set(
            self,
            *,
            user_id: str,
            authz_version: int,
            scope: str,
            org_id: Optional[str],
            codes: List[str],
    ) -> None:
        """写入权限快照；失败只影响命中率，不影响鉴权结果

        Args:
            user_id: 用户 ID
            authz_version: 授权快照版本
            scope: 作用域（platform / organization）
            org_id: 组织 ID；平台作用域为 None
            codes: 排序后的权限码列表
        """
        key = build_authz_snapshot_key(
            user_id=user_id,
            authz_version=authz_version,
            scope=scope,
            org_id=org_id,
        )
        try:
            await get_redis().client.set(
                key,
                json.dumps(sorted(codes)),
                ex=_TTL_SECONDS,
            )
        except Exception as exc:
            AUTHZ_SNAPSHOT_CACHE.labels(result="write_error").inc()
            _warn_once("write", exc)
