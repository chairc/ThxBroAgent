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

"""并发优化: 基于Redis Sorted Set的沙箱TTL延迟任务管理器

替代 agent_service.py 的 _sandbox_ttl_tasks: Dict[str, asyncio.Task] 进程内字典,
支持多API实例共享 + API重启后不丢失。

设计要点:
- schedule: ZADD session_id → expire_timestamp(到期时间戳)
- cancel: ZREM从队列移除(原子操作,消费者不会再拾取)
- consume_expired: ZRANGEBYSCORE + ZREM(原子移除,保证多消费者不重复处理)

二级TTL支持(hibernate启用时):
- 休眠队列: 到期后pause沙箱(释放CPU,保留内存)
- 销毁队列: 到期后destroy沙箱(释放内存,防OOM)
"""
import asyncio
import logging
import time
from typing import List, Callable, Awaitable, Optional

from app.infrastructure.storage.redis import RedisClient

logger = logging.getLogger(__name__)

# Redis key定义
_HIBERNATE_QUEUE_KEY = "sandbox_ttl:hibernate_queue"  # 休眠延迟队列
_DESTROY_QUEUE_KEY = "sandbox_ttl:destroy_queue"      # 销毁延迟队列
# 回调失败重试计数(Hash,1小时过期): 超过上限后放弃重排,由TTL对账兜底
_RETRY_COUNTER_KEY = "sandbox_ttl:retry_counter"
_MAX_CALLBACK_RETRY = 3          # 单条目最多重排次数
_RETRY_BASE_DELAY_SECONDS = 300  # 首次重试延迟,按次数线性递增


class SandboxTtlManager:
    """基于Redis Sorted Set的沙箱TTL延迟任务管理器

    替代进程内asyncio.Task字典,支持多实例共享+重启不丢失。

    工作流程:
    1. schedule(session_id): 将session_id加入Sorted Set,score为到期时间戳
    2. cancel(session_id): 从Sorted Set移除(ZREM原子操作)
    3. consume_*_expired(): 消费者轮询调用,获取已过期的session_id
       - ZRANGEBYSCORE获取过期成员
       - ZREM原子移除(返回1=本消费者获得处理权,返回0=已被其他消费者处理)
    """

    def __init__(self, redis_client: RedisClient) -> None:
        self._redis = redis_client
        self._consumer_task: Optional[asyncio.Task] = None

    async def schedule(
            self,
            session_id: str,
            hibernate_ttl_seconds: int = 0,
            destroy_ttl_seconds: int = 7200,
    ) -> None:
        """注册沙箱延迟销毁任务

        Args:
            session_id: 会话ID
            hibernate_ttl_seconds: 休眠TTL(秒),>0时注册休眠队列;=0时不休眠
            destroy_ttl_seconds: 销毁TTL(秒),从现在起经过此时长后销毁
        """
        now = time.time()
        try:
            # 休眠队列(可选,hibernate_ttl>0时注册)
            if hibernate_ttl_seconds > 0:
                await self._redis.client.zadd(
                    _HIBERNATE_QUEUE_KEY,
                    {session_id: now + hibernate_ttl_seconds},
                )
            # 销毁队列(始终注册)
            await self._redis.client.zadd(
                _DESTROY_QUEUE_KEY,
                {session_id: now + destroy_ttl_seconds},
            )
            logger.debug(
                f"Session [{session_id}] sandbox TTL registered: "
                f"hibernate={hibernate_ttl_seconds}s, destroy={destroy_ttl_seconds}s"
            )
        except Exception as e:
            logger.warning(f"Session [{session_id}] sandbox TTL registration failed (non-blocking): {e}")

    async def cancel(self, session_id: str) -> None:
        """取消延迟销毁(续接会话复用沙箱时调用)

        ZREM原子操作: 从队列移除后,消费者不会再拾取此session_id

        Args:
            session_id: 会话 ID
        """
        try:
            await self._redis.client.zrem(_HIBERNATE_QUEUE_KEY, session_id)
            await self._redis.client.zrem(_DESTROY_QUEUE_KEY, session_id)
            logger.debug(f"Session [{session_id}] sandbox TTL cancelled (sandbox will be reused)")
        except Exception as e:
            logger.warning(f"Session [{session_id}] sandbox TTL cancellation failed (non-blocking): {e}")

    async def is_scheduled(self, session_id: str) -> bool:
        """会话是否仍在任一TTL队列中(泄漏对账用)

        Args:
            session_id: 会话 ID
        """
        try:
            hibernate_score = await self._redis.client.zscore(
                _HIBERNATE_QUEUE_KEY, session_id,
            )
            if hibernate_score is not None:
                return True
            destroy_score = await self._redis.client.zscore(
                _DESTROY_QUEUE_KEY, session_id,
            )
            return destroy_score is not None
        except Exception as e:
            logger.warning(f"Session [{session_id}] TTL queue lookup failed (treated as scheduled): {e}")
            return True

    async def consume_hibernate_expired(self) -> List[str]:
        """消费已过期的休眠任务(后台轮询调用)

        Returns:
            需要休眠的session_id列表
            ZREM原子移除保证多消费者不重复处理同一session
        """
        return await self._consume_expired(_HIBERNATE_QUEUE_KEY, "休眠")

    async def consume_destroy_expired(self) -> List[str]:
        """消费已过期的销毁任务(后台轮询调用)

        Returns:
            需要销毁的session_id列表
            ZREM原子移除保证多消费者不重复处理同一session
        """
        return await self._consume_expired(_DESTROY_QUEUE_KEY, "销毁")

    async def _consume_expired(self, queue_key: str, action: str) -> List[str]:
        """通用过期消费逻辑: ZRANGEBYSCORE + ZREM(原子移除)

        ZREM返回1表示本消费者成功移除(获得处理权),返回0表示已被其他消费者处理。
        session_id防御性解码: Redis默认返回bytes, decode_responses=True时返回str,
        此处统一解码为str,保证两种配置下都能正确传递给数据库查询。
        """
        now = time.time()
        try:
            # 获取所有已过期的session_id
            expired = await self._redis.client.zrangebyscore(queue_key, 0, now)
            if not expired:
                return []

            result: List[str] = []
            for raw_id in expired:
                # 防御性解码: bytes→str(decode_responses=False时), str直接使用
                session_id = raw_id.decode() if isinstance(raw_id, bytes) else raw_id
                # ZREM原子移除: 仅返回1时本消费者获得处理权
                removed = await self._redis.client.zrem(queue_key, session_id)
                if removed:
                    result.append(session_id)

            if result:
                logger.info(f"TTL consume: {len(result)} sessions require sandbox {action}")
            return result
        except Exception as e:
            logger.warning(f"TTL queue {action} consume error: {e}")
            return []

    # ==================== 后台消费循环 ====================

    async def start_consumer(
            self,
            hibernate_callback: Callable[[str], Awaitable[None]],
            destroy_callback: Callable[[str], Awaitable[None]],
            poll_interval: int = 10,
    ) -> None:
        """启动后台TTL消费循环

        Args:
            hibernate_callback: 休眠回调,传入session_id
            destroy_callback: 销毁回调,传入session_id
            poll_interval: 轮询间隔(秒)
        """
        if self._consumer_task and not self._consumer_task.done():
            logger.warning("TTL consumer loop already running, no need to start again")
            return

        async def _consumer_loop():
            logger.info(f"TTL consumer loop started, poll interval={poll_interval}s")
            while True:
                try:
                    # 1.消费休眠队列
                    hibernate_ids = await self.consume_hibernate_expired()
                    for sid in hibernate_ids:
                        asyncio.create_task(self._safe_callback(
                            hibernate_callback, sid, "休眠", _HIBERNATE_QUEUE_KEY,
                        ))

                    # 2.消费销毁队列
                    destroy_ids = await self.consume_destroy_expired()
                    for sid in destroy_ids:
                        asyncio.create_task(self._safe_callback(
                            destroy_callback, sid, "销毁", _DESTROY_QUEUE_KEY,
                        ))
                except asyncio.CancelledError:
                    break
                except Exception as e:
                    logger.warning(f"TTL consumer loop error: {e}")

                await asyncio.sleep(poll_interval)

        self._consumer_task = asyncio.create_task(_consumer_loop())

    async def stop_consumer(self) -> None:
        """停止TTL消费循环"""
        if self._consumer_task and not self._consumer_task.done():
            self._consumer_task.cancel()
            try:
                await self._consumer_task
            except asyncio.CancelledError:
                pass
            logger.info("TTL consumer loop stopped")

    async def _safe_callback(
            self,
            callback: Callable[[str], Awaitable[None]],
            session_id: str,
            action: str,
            queue_key: str,
    ) -> None:
        """安全执行回调；失败时重新入队重试，避免条目被 ZREM 后永久丢失

        消费流程先 ZREM 再回调，回调异常若直接丢弃，该会话沙箱将既不在队列
        也无人回收（真实泄漏根因）。此处按指数退避重排，超过上限才放弃
        （放弃后由 TTL 对账兜底重新登记）。
        """
        try:
            await callback(session_id)
            await self._clear_retry(session_id, action)
        except Exception as e:
            attempts = await self._bump_retry(session_id, action)
            if attempts > _MAX_CALLBACK_RETRY:
                logger.error(
                    f"Session [{session_id}] sandbox {action} callback failed {attempts} times consecutively, "
                    f"requeue abandoned (left to TTL reconciliation): {e}"
                )
                return
            delay = _RETRY_BASE_DELAY_SECONDS * attempts
            try:
                await self._redis.client.zadd(
                    queue_key, {session_id: time.time() + delay},
                )
                logger.warning(
                    f"Session [{session_id}] sandbox {action} callback failed (attempt {attempts}), "
                    f"retrying in {delay}s: {e}"
                )
            except Exception as requeue_error:
                logger.error(
                    f"Session [{session_id}] sandbox {action} callback failed and requeue failed: {requeue_error}"
                )

    async def _bump_retry(self, session_id: str, action: str) -> int:
        """累加重试次数(Redis Hash,1小时过期)"""
        try:
            count = await self._redis.client.hincrby(
                _RETRY_COUNTER_KEY, f"{action}:{session_id}", 1,
            )
            await self._redis.client.expire(_RETRY_COUNTER_KEY, 3600)
            return int(count)
        except Exception:
            return _MAX_CALLBACK_RETRY + 1  # 计数不可用时按超限处理,避免死循环

    async def _clear_retry(self, session_id: str, action: str) -> None:
        try:
            await self._redis.client.hdel(_RETRY_COUNTER_KEY, f"{action}:{session_id}")
        except Exception:
            pass