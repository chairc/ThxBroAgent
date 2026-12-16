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

"""用户级MCP/A2A工具配置缓存失效(统一入口)

背景:
- AgentService._build_user_tool_config 将按用户权限过滤后的配置快照缓存至
  Redis(user_tool_config:{user_id}, TTL=300s), 避免每次创建任务重复查4张表
- 原实现声称"admin接口变更时主动DEL缓存"但从未落地: 管理员启用/禁用MCP
  服务后, 用户在TTL窗口内创建的任务仍使用旧快照, 会话无法感知新工具

一致性策略(对齐session_list_cache统一入口模式):
- 服务级变更(启用/禁用/增删改MCP或A2A): 全量失效, 影响所有用户
- 权限级变更(用户授权调整): 单用户失效
- 失败语义: DEL失败由TTL(300s)兜底, 仅warning不阻断变更主流程
"""
import logging
from typing import Optional

from app.domain.ports.runtime.cache_keys import USER_TOOL_CONFIG_KEY_PREFIX

logger = logging.getLogger(__name__)

# 缓存Key前缀: user_tool_config:{user_id}(与AgentService写入侧共享,单一事实源)
# 缓存TTL(秒): 失效失败的最终一致兜底窗口
# 常量定义见 app.domain.ports.runtime.cache_keys
# 全量失效SCAN批大小(避免大Keyspace单批过大)
_SCAN_BATCH_SIZE = 500


async def invalidate_user_tool_config(user_id: Optional[str] = None) -> None:
    """失效用户工具配置缓存(幂等, 静默失败)

    Args:
        user_id: 指定用户时仅DEL该用户缓存(权限变更场景);
                 None时全量失效(SCAN批删, 服务级变更影响所有用户场景)
    """
    try:
        from app.infrastructure.storage.redis import get_redis
        client = get_redis().client
        if user_id is not None:
            await client.delete(f"{USER_TOOL_CONFIG_KEY_PREFIX}:{user_id}")
            return
        # 全量失效: SCAN游标遍历匹配Key, 分批批量DEL(不阻塞Redis, 批量减少往返)
        keys = [
            key async for key in client.scan_iter(
                match=f"{USER_TOOL_CONFIG_KEY_PREFIX}:*", count=_SCAN_BATCH_SIZE,
            )
        ]
        for batch_start in range(0, len(keys), _SCAN_BATCH_SIZE):
            await client.delete(*keys[batch_start:batch_start + _SCAN_BATCH_SIZE])
        if keys:
            logger.info(f"User tool config cache fully invalidated: cleared {len(keys)} user snapshots")
    except Exception as e:
        # 失效失败由TTL兜底(最大延迟=缓存TTL), 不阻断变更主流程
        logger.warning(
            f"User tool config cache invalidation failed (TTL fallback): user={user_id or 'ALL'}, error={e}"
        )
