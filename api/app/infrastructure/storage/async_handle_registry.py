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

"""E3异步工具句柄注册表(Redis): task_id→session_id 绑定与原子认领

数据结构:
- 绑定 key:  async:handle:{task_id} → {"session_id":...} (带TTL)
- 会话索引:  async:session:{session_id} → Set[task_id] (带TTL,唤醒聚合用)

核心语义:
- bind:   ShellTool P11异步启动时登记(幂等,覆盖写),回调可路由到所属会话
- claim:  沙箱回调到达时 GETDEL 原子认领——多副本并发回调仅一个成功,
          认领即消费(幂等注册表,防重复唤醒)
- session_pending: 唤醒聚合窗口内枚举同会话其他已挂起句柄(短窗批处理,
          减少多任务并发完成时的唤醒轮次)

TTL 自清理兜底: 覆盖最长任务生命周期;正常路径由 claim 完成消费,
未消费的残留绑定(如会话提前结束/沙箱丢失)到期自动消失,零运维。
"""
import json
import logging
from typing import Any, Dict, List, Optional

from app.infrastructure.storage.redis import get_redis

logger = logging.getLogger(__name__)

# 绑定TTL(秒): 覆盖最长任务生命周期+唤醒重试窗口,到期自清理
_HANDLE_TTL_SECONDS = 24 * 3600

_HANDLE_KEY_PREFIX = "async:handle:"
_SESSION_KEY_PREFIX = "async:session:"


class RedisAsyncHandleRegistry:
    """异步工具句柄注册表(Redis实现,多副本共享)"""

    def __init__(self) -> None:
        """构造函数,复用全局 Redis 客户端"""
        self._redis = get_redis()

    async def bind(self, task_id: str, session_id: str) -> bool:
        """登记句柄→会话绑定(ShellTool异步启动时调用)

        幂等: 重复 bind 同一 task_id 覆盖写(以最后归属为准)。
        写入失败返回 False 并降级(调用方退化为旧阻塞等待语义,不阻断任务启动)。

        Args:
            task_id: 任务 ID
            session_id: 会话 ID
        """
        if not task_id or not session_id:
            return False
        try:
            payload = json.dumps({"session_id": session_id}, ensure_ascii=False)
            await self._redis.client.set(
                f"{_HANDLE_KEY_PREFIX}{task_id}", payload, ex=_HANDLE_TTL_SECONDS,
            )
            await self._redis.client.sadd(
                f"{_SESSION_KEY_PREFIX}{session_id}", task_id,
            )
            await self._redis.client.expire(
                f"{_SESSION_KEY_PREFIX}{session_id}", _HANDLE_TTL_SECONDS,
            )
            return True
        except Exception as e:
            logger.warning(
                f"Async handle binding registration failed (degraded to blocking-wait semantics): "
                f"task_id={task_id}, session_id={session_id}, error={e}"
            )
            return False

    async def claim(self, task_id: str) -> Optional[Dict[str, Any]]:
        """原子认领句柄绑定(GETDEL,认领即消费)

        Returns:
            {"session_id": ...} 或 None(未绑定/已被其他回调认领)
        """
        if not task_id:
            return None
        try:
            raw = await self._redis.client.getdel(f"{_HANDLE_KEY_PREFIX}{task_id}")
            if not raw:
                return None
            binding = json.loads(raw)
            session_id = binding.get("session_id")
            if session_id:
                await self._redis.client.srem(
                    f"{_SESSION_KEY_PREFIX}{session_id}", task_id,
                )
            return binding
        except Exception as e:
            logger.warning(f"Async handle binding claim failed: task_id={task_id}, error={e}")
            return None

    async def session_pending(self, session_id: str) -> List[str]:
        """枚举会话当前挂起(未认领)的句柄列表(唤醒聚合窗口用)

        Args:
            session_id: 会话 ID
        """
        if not session_id:
            return []
        try:
            members = await self._redis.client.smembers(
                f"{_SESSION_KEY_PREFIX}{session_id}",
            )
            return [m.decode("utf-8") if isinstance(m, bytes) else str(m) for m in members]
        except Exception as e:
            logger.warning(f"Failed to enumerate session pending handles: session_id={session_id}, error={e}")
            return []

    async def exists(self, task_id: str) -> bool:
        """查询句柄是否已绑定且未认领(挂起资格判定)

        仅绑定的句柄(ShellTool P11模式+开关开启时登记)具备回流唤醒能力,
        未绑定句柄(绑定失败/asyncio降级模式/MCP异步任务)走既有阻塞等待。
        Redis 异常按未绑定处理(保守回退旧行为)。

        Args:
            task_id: 任务 ID
        """
        if not task_id:
            return False
        try:
            return bool(await self._redis.client.exists(f"{_HANDLE_KEY_PREFIX}{task_id}"))
        except Exception as e:
            logger.warning(f"Async handle binding lookup failed (treated as unbound): task_id={task_id}, error={e}")
            return False

    async def drop(self, task_id: str) -> None:
        """显式删除句柄绑定(挂起快路径秒回后不再需要回流唤醒)

        Args:
            task_id: 任务 ID
        """
        if not task_id:
            return
        try:
            raw = await self._redis.client.getdel(f"{_HANDLE_KEY_PREFIX}{task_id}")
            if raw:
                binding = json.loads(raw)
                session_id = binding.get("session_id")
                if session_id:
                    await self._redis.client.srem(
                        f"{_SESSION_KEY_PREFIX}{session_id}", task_id,
                    )
        except Exception as e:
            logger.warning(f"Async handle binding deletion failed: task_id={task_id}, error={e}")