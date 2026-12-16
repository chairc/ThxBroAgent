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

"""会话列表Redis缓存(T1.2, 1000人并发方案)

背景: 会话列表SSE在兜底轮询(30s)与降级纯轮询(5s)时每次都查DB;
1000人在线时轮询查询QPS显著。缓存命中后查询不落库。

一致性策略(最终一致, 列表展示容忍秒级延迟):
- 读: 命中直接返回; 未命中经singleflight锁(进程内per-user)防击穿后查库重建
- 写失效: 会话变更通知点(session_service._notify_session_update)同步DEL,
  与Pub/Sub发布同点, 单一失效入口
- TTL兜底: 30s自动过期, 覆盖DEL丢失(如Redis抖动)场景

降级: Redis不可用时get返回None(直接查库), set/invalidate静默失败,
不影响任何主流程。
"""
import asyncio
import json
import logging
from typing import Dict, List, Optional

from app.domain.sessions.models.session import Session
from app.core.config import get_settings

logger = logging.getLogger(__name__)

# 缓存Key前缀: session:list:{user_id}
_KEY_PREFIX = "session:list:"


class SessionListCache:
    """会话列表缓存(进程内单例, 见 get_session_list_cache)"""

    def __init__(self) -> None:
        # singleflight锁: 同user并发重建仅放行一个, 其余等待后读缓存
        self._rebuild_locks: Dict[str, asyncio.Lock] = {}

    # ---------- 对外接口 ----------

    async def get(self, user_id: str) -> Optional[List[Session]]:
        """读取用户会话列表缓存

        Returns:
            缓存命中返回会话列表; 未命中/开关关闭/Redis异常返回None(调用方查库)
        """
        from app.core.metrics import observe_cache_result
        if not get_settings().session_list_cache_enabled:
            observe_cache_result("disabled")
            return None
        try:
            from app.infrastructure.storage.redis import get_redis
            raw = await get_redis().client.get(f"{_KEY_PREFIX}{user_id}")
            if raw is None:
                observe_cache_result("miss")
                return None
            items = json.loads(raw)
            observe_cache_result("hit")
            return [Session.model_validate(item) for item in items]
        except Exception as e:
            # Redis异常降级: 视为未命中, 直接查库
            observe_cache_result("error")
            logger.warning(f"Session list cache read failed (falling back to DB): user={user_id}, error={e}")
            return None

    async def set(self, user_id: str, sessions: List[Session]) -> None:
        """写入用户会话列表缓存(轻量列表快照, 失败静默)

        Args:
            user_id: 用户 ID
            sessions: 会话列表
        """
        if not get_settings().session_list_cache_enabled:
            return
        try:
            from app.infrastructure.storage.redis import get_redis
            ttl = get_settings().session_list_cache_ttl_seconds
            payload = json.dumps(
                [s.model_dump(mode="json") for s in sessions], ensure_ascii=False,
            )
            await get_redis().client.set(f"{_KEY_PREFIX}{user_id}", payload, ex=ttl)
        except Exception as e:
            logger.warning(f"Session list cache write failed (non-blocking): user={user_id}, error={e}")

    async def invalidate(self, user_id: Optional[str]) -> None:
        """失效用户会话列表缓存(会话变更时调用, 幂等)

        Args:
            user_id: 用户 ID
        """
        if not user_id:
            return
        try:
            from app.infrastructure.storage.redis import get_redis
            await get_redis().client.delete(f"{_KEY_PREFIX}{user_id}")
        except Exception as e:
            # DEL失败由TTL兜底(最大延迟=缓存TTL), 不阻断变更主流程
            logger.warning(f"Session list cache invalidation failed (TTL fallback): user={user_id}, error={e}")

    def rebuild_lock(self, user_id: str) -> asyncio.Lock:
        """获取该用户的重建singleflight锁(进程内)

        Args:
            user_id: 用户 ID
        """
        lock = self._rebuild_locks.get(user_id)
        if lock is None:
            lock = asyncio.Lock()
            self._rebuild_locks[user_id] = lock
        return lock

    def drop_lock(self, user_id: str) -> None:
        """清理无争用的重建锁(防止dict无限增长)

        Args:
            user_id: 用户 ID
        """
        lock = self._rebuild_locks.get(user_id)
        if lock is not None and not lock.locked():
            self._rebuild_locks.pop(user_id, None)


# 进程级单例
_session_list_cache: Optional[SessionListCache] = None


def get_session_list_cache() -> SessionListCache:
    """获取会话列表缓存单例"""
    global _session_list_cache
    if _session_list_cache is None:
        _session_list_cache = SessionListCache()
    return _session_list_cache


async def notify_session_list_updated(user_id: Optional[str]) -> None:
    """会话列表变更统一通知入口(失效缓存 + Pub/Sub广播, 顺序关键)

    供 SessionService 与 AgentService 的所有会话变更点调用
    (创建/标题/未读/删除/消息投递/会话完结), 消除双副本实现漂移。

    顺序: 先失效列表缓存再publish —— 保证SSE订阅者收到通知重查时
    必然读库重建(含本次变更); 反序则订阅者可能命中旧缓存导致签名
    不变不推送, 变更要等缓存TTL过期才可见(30~60s延迟)。

    失败语义: 各步骤独立静默(仅warning) —— DEL失败由30s TTL兜底,
    publish失败由SSE兜底轮询补偿, 均不阻断变更主流程。
    user_id为None(自动化任务无归属)直接跳过。

    Args:
        user_id: 用户 ID
    """
    if not user_id:
        return
    try:
        await get_session_list_cache().invalidate(user_id)
    except Exception as e:
        logger.warning(f"Session list cache invalidation failed (TTL fallback, non-blocking): {e}")
    try:
        from app.infrastructure.storage.redis import get_redis
        await get_redis().client.publish(f"session_updates:{user_id}", "updated")
    except Exception as e:
        logger.warning(f"Failed to publish session change notification (non-blocking): {e}")