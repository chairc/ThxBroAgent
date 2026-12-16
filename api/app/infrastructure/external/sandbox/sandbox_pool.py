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

"""并发优化: 沙箱预热池 — 预创建待命沙箱,消除冷启动延迟

工作原理:
- 后台维护 min_size 个待命沙箱
- 用户请求时从池中领取(0ms),池自动异步补充
- 预热沙箱超过 max_idle_seconds 未被领取则回收

防竞态设计:
- acquire()使用Queue.get_nowait()原子操作,同一沙箱不会被两个acquire同时拿到
- 回收超时沙箱时先从Queue取出(原子),再destroy,避免回收与领取竞态

配置(.env):
- SANDBOX_POOL_ENABLED=true/false
- SANDBOX_POOL_MIN_SIZE=5
- SANDBOX_POOL_MAX_SIZE=20
- SANDBOX_POOL_MAX_IDLE_SECONDS=600
"""
import asyncio
import logging
import random
import time
from typing import Callable, Awaitable, Optional, Tuple

from app.domain.ports.sandbox.sandbox import Sandbox

logger = logging.getLogger(__name__)

# 沙箱工厂类型: 无参异步调用,返回Sandbox实例
SandboxFactory = Callable[[], Awaitable[Sandbox]]

# 初始填充错峰与节奏控制(生产事件根因修复: 多副本同刻重启的预热风暴)
_INITIAL_FILL_JITTER_MAX_SECONDS = 15.0   # 副本错峰随机延迟上限(3副本有效错开)
_INITIAL_FILL_INTERVAL_SECONDS = 5.0      # 相邻两个沙箱创建的最小间隔(摊开Chromium冷启动)


class _PooledSandbox:
    """包装预热沙箱及其入池时间,用于空闲超时回收

    health_checked标记入池前已完成ensure_sandbox校验,
    acquire方可据此跳过_create_task中的重试循环(节省2~10s)。
    """

    __slots__ = ("sandbox", "pooled_at", "health_checked")

    def __init__(self, sandbox: Sandbox, health_checked: bool = False) -> None:
        self.sandbox = sandbox
        self.pooled_at = time.monotonic()
        self.health_checked = health_checked


class SandboxPool:
    """沙箱预热池: 预创建待命沙箱,消除冷启动延迟

    线程安全设计:
    - asyncio.Queue提供原子get/put,保证同一沙箱不会被重复分配
    - _lock保护initialize/reclaim的读-改-写操作
    - 补充任务异步执行,不阻塞acquire调用方
    """

    def __init__(
            self,
            sandbox_factory: SandboxFactory,
            min_size: int = 5,
            max_size: int = 20,
            max_idle_seconds: int = 600,
            prewarm_hook: Optional[Callable[[Sandbox], Awaitable[None]]] = None,
    ) -> None:
        """初始化沙箱预热池

        Args:
            sandbox_factory: 沙箱创建工厂(如DockerSandbox.create)
            min_size: 最小预热数量(池中维持的待命沙箱数)
            max_size: 最大预热数量(Queue容量上限)
            max_idle_seconds: 预热沙箱最大空闲时长(秒),超时回收
            prewarm_hook: 入池前预热钩子(如技能脚本预同步,可选)
                失败仅告警不阻断入池——运行时任务路径的增量同步兜底。
        """
        self._factory = sandbox_factory
        self._min_size = min_size
        self._max_size = max_size
        self._max_idle_seconds = max_idle_seconds
        self._prewarm_hook = prewarm_hook
        self._pool: asyncio.Queue[_PooledSandbox] = asyncio.Queue(maxsize=max_size)
        self._lock = asyncio.Lock()
        self._initialized = False
        self._reclaim_task: Optional[asyncio.Task] = None
        # 连续补充失败计数(用于趋势监控和退避策略)
        self._consecutive_failures: int = 0
        # 补充任务去重锁(防止acquire高频触发时创建过多_replenish任务)
        self._replenish_lock = asyncio.Lock()
        # 关闭标志: 置位后_replenish不再向池中放入新成员(在途容器就地销毁),
        # 与_replenish_tasks共同保证shutdown无条件销毁池成员(不留running孤儿)
        self._closed = False
        # 在途补充任务集合(供shutdown取消并等待其完成自我清理)
        self._replenish_tasks: set = set()

    def warm_count(self) -> int:
        """当前池内待命沙箱数(供可观测性采集,不暴露内部队列)"""
        return self._pool.qsize()

    def set_prewarm_hook(self, hook: Callable[[Sandbox], Awaitable[None]]) -> None:
        """设置沙箱预热完成回调

        Args:
            hook: 预热完成回调
        """
        self._prewarm_hook = hook

    async def initialize(self) -> None:
        """启动时预创建 min_size 个沙箱(异步补充,不阻塞应用启动)

        初始填充改为单任务串行 + 副本错峰jitter(生产事件根因修复):
        旧版for循环一次性spawn N个补充任务,多副本同时重启时(如滚动发布)
        同秒并发预热10+个沙箱,10余个Chromium/Xvfb冷启动打满VM CPU,
        全体supervisor HTTP假死(ensure_sandbox持续read-timeout),
        落在窗口内的会话长时间无输出(会话99ffdf60/00b2f445根因)。
        """
        async with self._lock:
            if self._initialized:
                return
            self._initialized = True

        # 单任务串行填充(内部含jitter错峰与创建间隔),不阻塞应用启动
        task = asyncio.create_task(self._initial_fill())
        self._replenish_tasks.add(task)
        task.add_done_callback(self._replenish_tasks.discard)

        # 启动后台空闲回收任务
        if self._max_idle_seconds > 0:
            self._reclaim_task = asyncio.create_task(self._reclaim_loop())

        logger.info(
            f"Sandbox warm pool started: min={self._min_size}, max={self._max_size}, "
            f"max_idle={self._max_idle_seconds}s"
        )

    async def _initial_fill(self) -> None:
        """串行补满池至min_size(带副本错峰jitter与创建间隔,防预热风暴)

        - jitter: 多副本同刻重启时按随机延迟错开各自的首个沙箱创建
        - 间隔: 每建一个等待FILL_INTERVAL,把N个Chromium冷启动在时间上摊开,
          避免瞬时打满VM CPU导致存量supervisor假死
        """
        # 副本错峰: 0~15s随机延迟(生产3副本场景下有效错开首批创建)
        jitter = random.uniform(0, _INITIAL_FILL_JITTER_MAX_SECONDS)
        if jitter > 0.01:
            logger.info(f"Warm pool initial fill staggered delay {jitter:.1f}s (multi-replica storm prevention)")
            await asyncio.sleep(jitter)

        filled = 0
        while not self._closed and self._pool.qsize() < self._min_size:
            before = self._pool.qsize()
            await self._replenish()  # 自带锁去重,与acquire/reclaim补充互斥
            if self._pool.qsize() > before:
                filled += 1
            # 创建间隔摊开冷启动负载(含失败场景,防止密集重试施压Docker daemon)
            await asyncio.sleep(_INITIAL_FILL_INTERVAL_SECONDS)
        if filled:
            logger.info(f"Warm pool initial fill complete: added {filled} standby sandboxes")

    def _spawn_replenish(self) -> None:
        """启动一个补充任务并登记在途集合(shutdown据此收敛,避免容器无人销毁)"""
        task = asyncio.create_task(self._replenish())
        self._replenish_tasks.add(task)
        task.add_done_callback(self._replenish_tasks.discard)

    async def acquire(self) -> Tuple[Sandbox, bool]:
        """从池中获取一个预热沙箱,池空时降级为即时创建

        返回元组(sandbox, health_checked),health_checked=True表示入池前
        已完成ensure_sandbox校验,调用方可跳过或简化健康校验(节省2~10s)。

        Returns:
            (Sandbox, bool): (沙箱实例, 是否已通过入池前健康校验)
        """
        try:
            pooled = self._pool.get_nowait()
            # 异步补充池(不阻塞当前请求)
            self._spawn_replenish()
            logger.info(
                f"Acquired sandbox from warm pool [{pooled.sandbox.id}] (execution_env={pooled.sandbox.env_type}), "
                f"health_checked={pooled.health_checked}, "
                f"remaining in pool {self._pool.qsize()}"
            )
            return pooled.sandbox, pooled.health_checked
        except asyncio.QueueEmpty:
            logger.warning("Warm pool empty, falling back to on-demand sandbox creation (cold start)")
            sandbox = await self._factory()
            # 即时创建的沙箱未入池校验,health_checked=False
            return sandbox, False

    async def _replenish(self) -> None:
        """补充一个预热沙箱到池中(失败仅记录警告,不影响其他补充任务)

        入池前完成ensure_sandbox健康校验,确保acquire方拿到的沙箱
        可直接使用,将健康校验时间(2~10s)从请求路径移到后台预热路径。
        校验失败的沙箱直接销毁丢弃,不入池(避免坏沙箱流入请求路径)。

        补充任务去重 + 连续失败计数 + 退避重试。
        高并发acquire时防止创建过多_replenish任务(浪费CPU/内存),
        连续失败时指数退避避免对已过载的Docker daemon持续施压。

        关闭竞态保证: 池关闭(_closed=True)后容器绝不入池——要么在入池前被本方法
        就地销毁,要么在任务被取消时于CancelledError处理中销毁,避免running孤儿。
        """
        # 去重 — 已有其他_replenish任务在执行时跳过(防止并发风暴)
        if self._replenish_lock.locked():
            return
        async with self._replenish_lock:
            if self._closed or self._pool.qsize() >= self._min_size:
                return
            sandbox: Optional[Sandbox] = None
            try:
                sandbox = await self._factory()
                # 入池前健康校验(ensure_sandbox内部含指数退避重试)
                # 校验失败销毁沙箱不入池,避免坏沙箱流入请求路径
                try:
                    await sandbox.ensure_sandbox()
                    health_checked = True
                except Exception as e:
                    logger.warning(
                        f"Warm sandbox [{sandbox.id}] pre-pool health check failed, destroyed and discarded: {e}"
                    )
                    await sandbox.destroy()
                    self._consecutive_failures += 1
                    self._log_failure_trend()
                    return
                # 入池前预热钩子(技能脚本预同步——把新沙箱首任务的全量上传
                # 耗时从请求路径移到后台预热路径)。失败仅告警不阻断入池:
                # 任务启动路径的增量同步(manifest md5比对)自然兜底。
                if self._prewarm_hook is not None:
                    try:
                        await self._prewarm_hook(sandbox)
                    except Exception as e:
                        logger.warning(
                            f"Warm sandbox [{sandbox.id}] prewarm hook failed (pool entry degraded, task path fallback): {e}"
                        )
                # 关闭竞态: 容器创建期间池已关闭,此时入池将无人销毁,就地销毁
                if self._closed:
                    logger.info(f"Warm pool closed, destroying in-flight warm sandbox [{sandbox.id}]")
                    await sandbox.destroy()
                    return
                await self._pool.put(_PooledSandbox(sandbox, health_checked=health_checked))
                self._consecutive_failures = 0  # 成功,重置失败计数
                logger.debug(
                    f"Warm sandbox [{sandbox.id}] added to pool (health_checked), "
                    f"current pool size {self._pool.qsize()}"
                )
            except asyncio.CancelledError:
                # shutdown取消在途补充任务: 已创建的容器必须销毁(池已不再接管它)
                if sandbox is not None:
                    try:
                        await sandbox.destroy()
                        logger.info(f"Warm pool shutting down, destroyed in-flight warm sandbox [{sandbox.id}]")
                    except Exception as e:
                        logger.warning(f"Failed to destroy in-flight warm sandbox [{sandbox.id}]: {e}")
                raise
            except Exception as e:
                self._consecutive_failures += 1
                self._log_failure_trend()
                logger.warning(f"Failed to replenish warm sandbox (consecutive {self._consecutive_failures} times): {e}")

    def _log_failure_trend(self) -> None:
        """连续失败趋势日志(每5次输出一次WARNING,便于运维发现持续故障)"""
        if self._consecutive_failures % 5 == 0:
            logger.warning(
                f"Sandbox warm pool replenishment failed {self._consecutive_failures} times consecutively, "
                f"current pool size {self._pool.qsize()}/{self._min_size}, "
                f"possible causes: Docker daemon overloaded/slow image pull/insufficient resources"
            )

    async def _reclaim_loop(self) -> None:
        """后台循环回收超时未领取的预热沙箱

        防竞态: 先从Queue取出(原子),判断超时后再决定放回或销毁。
        取出后的沙箱不在Queue中,acquire不会拿到同一个。
        """
        check_interval = max(self._max_idle_seconds // 2, 60)
        while True:
            try:
                await asyncio.sleep(check_interval)
                await self._reclaim_idle()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.warning(f"Warm pool idle reclaim loop error: {e}")

    async def _reclaim_idle(self) -> None:
        """回收超时未领取的预热沙箱

        修复: 原逻辑仅在池中非超时沙箱数>=min_size时才回收超时沙箱,
        导致池低于min_size时超时(可能已失效)的沙箱被保留并可能被acquire获取。
        新逻辑: 始终销毁超时沙箱(它们可能已失效),同时触发异步补充保持池容量。
        """
        now = time.monotonic()
        reclaimed: list = []
        # 取出所有沙箱检查,未超时的放回
        checked: list = []
        while not self._pool.empty():
            try:
                pooled = self._pool.get_nowait()
            except asyncio.QueueEmpty:
                break
            idle_seconds = now - pooled.pooled_at
            if idle_seconds > self._max_idle_seconds:
                reclaimed.append(pooled.sandbox)
            else:
                checked.append(pooled)

        # 放回未超时的沙箱
        for pooled in checked:
            await self._pool.put(pooled)

        # 销毁超时沙箱(此时acquire已拿不到它们)
        for sandbox in reclaimed:
            try:
                await sandbox.destroy()
                logger.debug(f"Reclaimed timed-out warm sandbox [{sandbox.id}]")
            except Exception as e:
                logger.warning(f"Failed to reclaim warm sandbox: {e}")

        # 回收后异步补充,保持池容量(不阻塞回收循环)
        if reclaimed:
            replenish_count = min(len(reclaimed), self._min_size - self._pool.qsize())
            for _ in range(max(replenish_count, 0)):
                self._spawn_replenish()

    async def shutdown(self) -> None:
        """关闭预热池: 拒绝新成员,收敛在途补充任务,销毁全部待命沙箱

        无条件销毁保证(修复: 原实现只清空队列,在途_replenish创建的容器
        会因"关闭后才入池"或"任务被进程带崩"而残留为running孤儿):
        1.置_closed阻断新成员入池(容器创建期间跨越关闭点者就地销毁)
        2.取消并等待在途补充任务(其在CancelledError处理中销毁已创建的容器)
        3.清空队列并销毁"已入池未领取"的成员
        """
        # 1.置关闭标志: 在途/后续_replenish不再向池中放入新成员
        self._closed = True

        # 2.取消后台回收任务
        if self._reclaim_task and not self._reclaim_task.done():
            self._reclaim_task.cancel()
            try:
                await self._reclaim_task
            except asyncio.CancelledError:
                pass

        # 3.收敛在途补充任务(取消后等待其完成容器销毁)
        pending = [task for task in self._replenish_tasks if not task.done()]
        for task in pending:
            task.cancel()
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)
            logger.info(f"Sandbox warm pool closed: converged {len(pending)} in-flight replenish tasks")

        # 4.销毁所有待命沙箱
        destroyed = 0
        while not self._pool.empty():
            try:
                pooled = self._pool.get_nowait()
            except asyncio.QueueEmpty:
                break
            try:
                await pooled.sandbox.destroy()
                destroyed += 1
            except Exception as e:
                logger.warning(f"Failed to close warm sandbox: {e}")

        logger.info(f"Sandbox warm pool closed, destroyed {destroyed} standby sandboxes")
