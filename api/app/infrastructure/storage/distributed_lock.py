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

"""并发优化: 基于Redis SET NX EX的分布式会话锁

替代 agent_service.py 的 _session_locks: Dict[str, asyncio.Lock] 进程内字典,
支持多API实例跨进程互斥。TTL=300s防止持有者崩溃导致死锁。

设计要点:
- acquire: SET key value NX EX (原子操作,仅key不存在时设置)
- release: DEL key (持有者主动释放)
- TTL兜底: 300s后自动过期,防止进程崩溃导致死锁
- 非阻塞: acquire立即返回True/False,不等待(避免Redis连接长时间占用)

加固模式(P1-4, hardened=True, 由 SESSION_LOCK_HARDENED 控制):
- owner token: 锁值为 host:pid:uuid, 跨副本判定只认锁值
- release: Lua 比对删除, 非持有者不删
- 续期: 独立 Task 按 ttl/3 续期; 抖动重试; 丢失先重抢, 重抢失败标记丢失
  由 AgentService 复用停止链路主动中止本轮, 避免同会话并发双跑
- 关闭态(hardened=False)逐字节等同改动前实现
"""
import asyncio
import logging
import os
import socket
import time
import uuid
from typing import Dict, Optional

from app.core import metrics
from app.infrastructure.storage.redis import RedisClient

logger = logging.getLogger(__name__)

# 锁TTL(秒): 防止持有者崩溃导致死锁,5分钟覆盖大多数任务执行时长
_LOCK_TTL = 300

# 阻塞式acquire的轮询间隔(秒)
_ACQUIRE_POLL_INTERVAL = 0.5

# 续期: 单次tick内的重试次数与间隔(应对Redis瞬时抖动)
_RENEW_RETRY_ATTEMPTS = 3
_RENEW_RETRY_INTERVAL = 1.0

# 比对删除: 仅当锁值等于本进程token时删除(非持有者不删)
_RELEASE_SCRIPT = """
if redis.call('get', KEYS[1]) == ARGV[1] then
    return redis.call('del', KEYS[1])
end
return 0
"""

# 比对续期: 仅当锁值等于本进程token时重置TTL
_RENEW_SCRIPT = """
if redis.call('get', KEYS[1]) == ARGV[1] then
    return redis.call('expire', KEYS[1], ARGV[2])
end
return 0
"""


class RedisSessionLock:
    """基于Redis SET NX EX的分布式会话锁

    替代进程内asyncio.Lock,支持多API实例跨进程互斥。
    TTL=300s防止持有者崩溃导致死锁。

    通用化设计(): 支持自定义key_prefix和ttl,可复用于定时任务锁等场景:
    - 会话锁: key_prefix="session_lock", ttl=300s (默认)
    - 定时任务锁: key_prefix="scheduled_task_lock", ttl=7200s

    使用方式:
        if not await lock.acquire(session_id):
            # 锁已被持有,拒绝并发
        try:
            # 执行业务逻辑
        finally:
            await lock.release(session_id)
    """

    def __init__(
            self,
            redis_client: RedisClient,
            key_prefix: str = "session_lock",
            ttl: int = _LOCK_TTL,
            *,
            hardened: bool = False,
    ) -> None:
        self._redis = redis_client
        self._key_prefix = key_prefix
        self._ttl = ttl
        self._hardened = hardened
        # 加固态: 本进程持有的token/续期任务/最近成功续期时刻/确认丢失标记
        self._tokens: Dict[str, str] = {}
        self._renew_tasks: Dict[str, asyncio.Task] = {}
        self._last_renew_ok: Dict[str, float] = {}
        self._lost: set[str] = set()

    @property
    def redis_client(self) -> RedisClient:
        """暴露底层RedisClient,供其它分布式原语复用同一连接池

        跨实例停止标记(_stop_requested)复用此RedisClient,
        避免AgentService额外注入RedisClient造成依赖膨胀。
        """
        return self._redis

    async def acquire(self, session_id: str) -> bool:
        """非阻塞尝试获取会话锁,成功返回True,失败返回False

        使用SET NX EX原子操作: 仅key不存在时设置,同时设置TTL

        Args:
            session_id: 会话 ID
        """
        if self._hardened:
            return await self._acquire_hardened(session_id)
        key = self._key(session_id)
        try:
            result = await self._redis.client.set(
                key, "locked", nx=True, ex=self._ttl
            )
            if result:
                logger.debug(f"[{self._key_prefix}][{session_id}]distributed lock acquired")
                return True
            logger.debug(f"[{self._key_prefix}][{session_id}]distributed lock already held, acquire failed")
            return False
        except Exception as e:
            logger.error(f"[{self._key_prefix}][{session_id}]distributed lock acquire error: {e}")
            return False

    async def acquire_with_wait(
            self, session_id: str, timeout: float = 30.0
    ) -> bool:
        """阻塞式获取会话锁(轮询等待),超时返回False

        用于stop_session等需要等待当前操作完成的场景

        Args:
            session_id: 会话 ID
            timeout: 超时时间
        """
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if await self.acquire(session_id):
                return True
            await asyncio.sleep(_ACQUIRE_POLL_INTERVAL)
        logger.warning(f"[{self._key_prefix}][{session_id}]timed out waiting for distributed lock ({timeout}s)")
        return False

    async def release(self, session_id: str) -> None:
        """释放会话锁

        Args:
            session_id: 会话 ID
        """
        if self._hardened:
            await self._release_hardened(session_id)
            return
        key = self._key(session_id)
        try:
            await self._redis.client.delete(key)
            logger.debug(f"[{self._key_prefix}][{session_id}]distributed lock released")
        except Exception as e:
            logger.warning(f"[{self._key_prefix}][{session_id}]distributed lock release error (non-blocking): {e}")

    def is_lost(self, session_id: str) -> bool:
        """会话锁是否已确认丢失(加固态)

        供 AgentService 在既有停止检查中感知"锁已丢失且重抢失败",
        由 runner 主动中止本轮, 避免同会话并发双跑。关闭态恒为 False。

        Args:
            session_id: 会话 ID
        """
        return self._hardened and session_id in self._lost

    def _key(self, session_id: str) -> str:
        """构建Redis锁key"""
        return f"{self._key_prefix}:{session_id}"

    # ------------------------------------------------------------------
    # 加固态实现
    # ------------------------------------------------------------------
    def _new_token(self) -> str:
        """生成owner token: 跨副本只看锁值, 不依赖任何进程内状态"""
        return f"{socket.gethostname()}:{os.getpid()}:{uuid.uuid4().hex}"

    async def _acquire_hardened(self, session_id: str) -> bool:
        key = self._key(session_id)
        token = self._new_token()
        try:
            result = await self._redis.client.set(key, token, nx=True, ex=self._ttl)
        except Exception as e:
            logger.error(f"[{self._key_prefix}][{session_id}]distributed lock acquire error: {e}")
            return False
        if not result:
            logger.debug(f"[{self._key_prefix}][{session_id}]distributed lock already held, acquire failed")
            return False
        self._tokens[session_id] = token
        self._lost.discard(session_id)
        self._last_renew_ok[session_id] = time.monotonic()
        self._start_renewal(session_id)
        logger.debug(f"[{self._key_prefix}][{session_id}]distributed lock acquired (hardened)")
        return True

    async def _release_hardened(self, session_id: str) -> None:
        token = self._tokens.pop(session_id, None)
        # 先停续期再释放: 续期脚本比对token, 即便与DEL竞争也不会延长/删除他人的键
        self._stop_renewal(session_id)
        self._last_renew_ok.pop(session_id, None)
        if token is None:
            # 非持有者(如其它副本代删会话)不得删除他人的锁
            logger.debug(f"[{self._key_prefix}][{session_id}]release by non-owner ignored")
            return
        try:
            await self._redis.client.eval(
                _RELEASE_SCRIPT, 1, self._key(session_id), token
            )
            logger.debug(f"[{self._key_prefix}][{session_id}]distributed lock released (hardened)")
        except Exception as e:
            logger.warning(f"[{self._key_prefix}][{session_id}]distributed lock release error (non-blocking): {e}")

    def _start_renewal(self, session_id: str) -> None:
        """拉起续期Task(独立Task, 不绑定调用方context/cancel scope)"""
        self._stop_renewal(session_id)
        try:
            task = asyncio.create_task(self._renew_loop(session_id))
        except RuntimeError:
            logger.warning(f"[{self._key_prefix}][{session_id}]cannot create renewal task (event loop closed)")
            return
        self._renew_tasks[session_id] = task
        task.add_done_callback(lambda t: self._after_renew(session_id, t))

    def _stop_renewal(self, session_id: str) -> None:
        """取消续期Task: 只cancel不await

        释放Action多在SSE断连的anyio cancel scope中执行, await其它Task会被
        同一scope取消; 续期循环本身可随时中断, 无需等待其退出。
        """
        task = self._renew_tasks.pop(session_id, None)
        if task is not None and not task.done():
            task.cancel()

    def _after_renew(self, session_id: str, task: asyncio.Task) -> None:
        """续期Task收尾: 清理登记并吞掉取消/异常, 避免未取回异常告警"""
        if self._renew_tasks.get(session_id) is task:
            self._renew_tasks.pop(session_id, None)
        if task.cancelled():
            return
        exc = task.exception()
        if exc is not None:
            logger.warning(f"[{self._key_prefix}][{session_id}]renewal task exited with error: {exc}")

    async def _renew_loop(self, session_id: str) -> None:
        """续期循环: 间隔ttl/3, 失败按tick重试, 确认丢失后重抢或标记丢失"""
        interval = max(self._ttl // 3, 1)
        while True:
            await asyncio.sleep(interval)
            token = self._tokens.get(session_id)
            if token is None:
                return
            state = await self._renew_once(session_id, token)
            if state is True:
                self._last_renew_ok[session_id] = time.monotonic()
                continue
            if state is False:
                # 比对失败: 键已过期或被他人持有, 属确定性丢失
                if not await self._handle_lost(session_id):
                    return
                continue
            # 瞬时异常: 未超过TTL窗口则下个tick继续尝试
            last_ok = self._last_renew_ok.get(session_id, 0.0)
            if time.monotonic() - last_ok < self._ttl:
                logger.warning(f"[{self._key_prefix}][{session_id}]renewal failed, retrying next cycle")
                continue
            if not await self._handle_lost(session_id):
                return

    async def _renew_once(self, session_id: str, token: str) -> Optional[bool]:
        """单次续期

        Returns: True=续期成功, False=比对失败(确定性丢失), None=瞬时异常
        """
        key = self._key(session_id)
        for attempt in range(1, _RENEW_RETRY_ATTEMPTS + 1):
            try:
                result = await self._redis.client.eval(
                    _RENEW_SCRIPT, 1, key, token, self._ttl
                )
            except Exception as e:
                metrics.session_lock_renew_failed()
                logger.warning(
                    f"[{self._key_prefix}][{session_id}]renewal error (attempt {attempt}): {e}"
                )
                if attempt < _RENEW_RETRY_ATTEMPTS:
                    await asyncio.sleep(_RENEW_RETRY_INTERVAL)
                continue
            if int(result or 0) == 1:
                metrics.session_lock_renewed()
                logger.debug(f"[{self._key_prefix}][{session_id}]renewal succeeded")
                return True
            metrics.session_lock_renew_failed()
            logger.warning(f"[{self._key_prefix}][{session_id}]renewal compare failed (lock lost)")
            return False
        return None

    async def _handle_lost(self, session_id: str) -> bool:
        """锁丢失处置: 先重抢(Redis重启场景通常无竞争者), 抢不回才标记丢失

        Returns: True=已重抢并恢复续期, False=确认丢失(调用方退出续期循环)
        """
        key = self._key(session_id)
        token = self._new_token()
        try:
            regained = await self._redis.client.set(key, token, nx=True, ex=self._ttl)
        except Exception as e:
            logger.error(f"[{self._key_prefix}][{session_id}]reacquire after lock loss error: {e}")
            regained = None
        if regained:
            self._tokens[session_id] = token
            self._last_renew_ok[session_id] = time.monotonic()
            logger.warning(f"[{self._key_prefix}][{session_id}]reacquire after lock loss succeeded, renewal resumed")
            return True
        self._tokens.pop(session_id, None)
        self._lost.add(session_id)
        metrics.session_lock_lost()
        logger.error(
            f"[{self._key_prefix}][{session_id}]lock lost and reacquire failed (another holder exists or Redis unavailable), "
            f"aborting this round to prevent concurrent double-run"
        )
        return False