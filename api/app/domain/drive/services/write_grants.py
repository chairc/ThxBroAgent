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

"""文件库 Agent 协同写入授权。

授权键存 Redis，按“会话 + 文件”维度生效；Redis 异常时默认拒绝写入。
"""
import logging

from app.domain.ports.runtime.providers import get_redis

logger = logging.getLogger(__name__)

GRANT_TTL_SECONDS = 30 * 60


def grant_key(session_id: str, entry_id: str) -> str:
    """构造写入授权键

    Args:
        session_id: 会话 ID
        entry_id: 文件节点 ID
    """
    return f"drive:write_grant:{session_id}:{entry_id}"


async def grant_agent_write(session_id: str, entry_id: str) -> bool:
    """写入会话级文件写入授权

    Args:
        session_id: 会话 ID
        entry_id: 文件节点 ID

    Returns:
        bool: 授权成功返回 True；Redis 异常返回 False
    """
    try:
        await get_redis().client.set(
            grant_key(session_id, entry_id), "1", ex=GRANT_TTL_SECONDS,
        )
        return True
    except Exception as e:
        logger.warning(f"Drive write grant failed: session={session_id}, entry={entry_id}, error={e}")
        return False


async def has_agent_write_grant(session_id: str, entry_id: str) -> bool:
    """校验会话级文件写入授权(Redis 异常默认拒绝)

    Args:
        session_id: 会话 ID
        entry_id: 文件节点 ID
    """
    try:
        return bool(await get_redis().client.exists(grant_key(session_id, entry_id)))
    except Exception as e:
        logger.warning(f"Drive write grant check failed: session={session_id}, entry={entry_id}, error={e}")
        return False


async def revoke_agent_write(session_id: str, entry_id: str) -> None:
    """撤销会话级文件写入授权

    Args:
        session_id: 会话 ID
        entry_id: 文件节点 ID
    """
    try:
        await get_redis().client.delete(grant_key(session_id, entry_id))
    except Exception as e:
        logger.warning(f"Drive write grant revoke failed: session={session_id}, entry={entry_id}, error={e}")
