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

"""T5.1 跨worker分布式信号量(基于Redis ZSet + Lua原子操作)

背景: LLM限流原为每实例进程内asyncio.Semaphore(12 worker各自独立),
多副本部署下全局并发=12x配置值,远超上游500RPM配额,引发429风暴。

设计:
- 持有者登记: ZSet member=worker唯一持有id, score=租约到期时间戳(ms)
- acquire: Lua原子(清理过期持有者→ZCARD判容量→ZADD登记),容量满则退避轮询等待
- 租约续期: 持有期间后台task每lease_ttl/3续期(流式连接可达分钟级);
  续期失败静默(短暂Redis抖动由租约窗口吸收,持续失败退化为短暂超限,由上游429+tenacity兜底)
- release: ZREM自身member,成员清空时DEL key防残留
- 降级: Redis异常时回退进程内asyncio.Semaphore(可用性优先: 不能因Redis抖动阻断LLM调用;
  退化期间全局可能短暂超限,由上游限流自然纠正)

与RedisSessionLock的取舍: 分布式锁用SET NX(互斥=1),本原语需计数语义(N并发),
故用ZSet计数+score承载租约,member唯一性保证同一持有者不重复占用。

公平性: ZSet方案为先到先得(无严格FIFO),LLM排队场景可接受。
"""
import asyncio
import logging
import time
import uuid
from typing import Optional

from app.infrastructure.storage.redis import RedisClient, get_redis

logger = logging.getLogger(__name__)

# acquire原子脚本: 清过期持有者→容量判断→登记新持有者
# KEYS[1]=信号量ZSet; ARGV=[now_ms, lease_ms, capacity, member]
_ACQUIRE_LUA = """
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', ARGV[1])
if redis.call('ZCARD', KEYS[1]) < tonumber(ARGV[3]) then
    redis.call('ZADD', KEYS[1], ARGV[1] + tonumber(ARGV[2]), ARGV[4])
    return 1
end
return 0
"""

# release脚本: 移除自身持有,成员清空时清理key(幂等,member不存在返回0无害)
# KEYS[1]=信号量ZSet; ARGV=[member]
_RELEASE_LUA = """
redis.call('ZREM', KEYS[1], ARGV[1])
if redis.call('ZCARD', KEYS[1]) == 0 then
    redis.call('DEL', KEYS[1])
end
return 1
"""

# 续期脚本: 仅自身仍持有时刷新租约(已被清理则返回0,持有者感知后放弃续期)
# KEYS[1]=信号量ZSet; ARGV=[now_ms, lease_ms, member]
_RENEW_LUA = """
if redis.call('ZSCORE', KEYS[1], ARGV[3]) then
    redis.call('ZADD', KEYS[1], ARGV[1] + tonumber(ARGV[2]), ARGV[3])
    return 1
end
return 0
"""

_WAIT_INTERVAL_START = 0.2   # 排队轮询起始间隔(s)
_WAIT_INTERVAL_MAX = 1.0     # 轮询间隔退避上限(避免千级排队者高频打Redis)


class DistributedSemaphore:
    """跨worker计数信号量(Redis ZSet实现,容量全局共享)

    用法:
        sem = DistributedSemaphore("llm_sem:deepseek-v4:8", capacity=8)
        lease = await sem.acquire()      # 阻塞排队直到获得(Redis异常自动降级本地)
        try:
            ...  # 临界区(流式连接可分钟级持有,租约自动续期)
        finally:
            await sem.release(lease)
    """

    def __init__(self, key: str, capacity: int,
                 redis_client: Optional[RedisClient] = None,
                 lease_ttl_seconds: float = 30.0):
        if capacity <= 0:
            raise ValueError(f"信号量容量必须为正数: {capacity}")
        self._key = key
        self._capacity = capacity
        self._redis = redis_client
        self._lease_ms = int(lease_ttl_seconds * 1000)
        # 进程内降级信号量(Redis不可用时接管,容量与全局一致)
        self._fallback = asyncio.Semaphore(capacity)
        # Lua脚本惰性注册(register_script需client,构造期不触碰Redis保持零副作用)
        self._acquire_script = None
        self._release_script = None
        self._renew_script = None

    @property
    def key(self) -> str:
        """返回信号量使用的 Redis 键
        """
        return self._key

    async def acquire(self) -> Optional["DistributedLease"]:
        """获取一个槽位,容量满时退避轮询等待直到成功

        Returns:
            DistributedLease: 持有凭据(release/续期凭此识别),Redis降级期间返回None
            (降级语义由进程内信号量承担,调用方release(None)为无害操作)
        """
        if self._redis is None:
            self._redis = get_redis()
        member = uuid.uuid4().hex
        interval = _WAIT_INTERVAL_START
        while True:
            try:
                if self._acquire_script is None:
                    self._acquire_script = self._redis.client.register_script(_ACQUIRE_LUA)
                ok = await self._acquire_script(
                    keys=[self._key],
                    args=[int(time.time() * 1000), self._lease_ms,
                          self._capacity, member],
                )
                if ok:
                    lease = DistributedLease(self, member)
                    lease.start_renewal()
                    return lease
                # 容量满: 退避轮询(等待其他worker释放或持有者租约过期)
            except Exception as e:
                # Redis不可用: 降级进程内信号量(全局可能短暂超限,由上游429兜底)
                logger.warning(f"Distributed semaphore [{self._key}] Redis error, falling back to in-process rate limiting: {e}")
                await self._fallback.acquire()
                return None
            await asyncio.sleep(interval)
            interval = min(interval * 2, _WAIT_INTERVAL_MAX)

    async def release(self, lease: Optional["DistributedLease"]) -> None:
        """释放槽位(lease为None表示降级期获取,释放对应的进程内信号量)

        Args:
            lease: 租约
        """
        if lease is None:
            self._fallback.release()
            return
        lease.stop_renewal()
        try:
            if self._release_script is None:
                self._release_script = self._redis.client.register_script(_RELEASE_LUA)
            await self._release_script(keys=[self._key], args=[lease.member])
        except Exception as e:
            # 释放失败不阻断业务: 租约到期后ZREMRANGEBYSCORE自动回收该槽位
            logger.warning(f"Distributed semaphore [{self._key}] release failed (slot auto-reclaimed on lease expiry): {e}")


class DistributedLease:
    """槽位持有凭据(member唯一标识+后台续期task生命周期管理)"""

    def __init__(self, semaphore: DistributedSemaphore, member: str):
        self._semaphore = semaphore
        self.member = member
        self._renew_task: Optional[asyncio.Task] = None

    def start_renewal(self) -> None:
        """启动后台租约续期(每lease_ttl/3刷新,持有者崩溃后租约到期槽位自动回收)"""
        if self._renew_task is None or self._renew_task.done():
            self._renew_task = asyncio.create_task(self._renew_loop())

    def stop_renewal(self) -> None:
        """停止续期
        """
        if self._renew_task is not None and not self._renew_task.done():
            self._renew_task.cancel()

    async def _renew_loop(self) -> None:
        interval = max(self._semaphore._lease_ms / 3000.0, 1.0)
        while True:
            await asyncio.sleep(interval)
            try:
                if self._semaphore._renew_script is None:
                    self._semaphore._renew_script = (
                        self._semaphore._redis.client.register_script(_RENEW_LUA))
                ok = await self._semaphore._renew_script(
                    keys=[self._semaphore._key],
                    args=[int(time.time() * 1000),
                          self._semaphore._lease_ms, self.member],
                )
                if not ok:
                    # 槽位已被回收(持续续期失败/Redis侧清理): 停止续期避免空转
                    logger.warning(
                        f"Distributed semaphore [{self._semaphore._key}] lease expired, stopping renewal")
                    return
            except asyncio.CancelledError:
                raise
            except Exception as e:
                # 单次续期失败静默: 租约窗口(30s)吸收短暂Redis抖动
                logger.debug(f"Semaphore renewal failed (will retry): {e}")