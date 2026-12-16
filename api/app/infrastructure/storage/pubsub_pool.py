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

"""会话列表SSE订阅多路复用池(T1.1, 1000人并发方案)

背景: 原实现每个SSE会话列表连接临时创建 redis pubsub() 并独占一条连接,
连接数随在线用户线性增长(单worker池上限50时,>40用户即降级5s纯轮询)。

设计: 每 worker 进程共享 1 条专用 pubsub 连接, psubscribe 全部用户频道
(session_updates:*), 收到消息后按 user_id 分发到进程内订阅队列 —
连接数与用户数解耦, 12 workers 仅 12 条连接支撑全部订阅。

容错:
- 分发队列有界, 满则丢弃(兜底轮询保证最终一致, 与既有语义一致)
- 连接断开自动重连+重订阅(指数退避1s→30s), 重连期间 healthy 未置位,
  新订阅请求自动回退旧直连路径(调用方持有降级分支)
"""
import asyncio
import logging
from typing import Dict, List, Optional

from app.core.config import get_settings

logger = logging.getLogger(__name__)

# 订阅频道前缀(session_updates:{user_id}), 与 session_service 发布端约定
_CHANNEL_PATTERN = "session_updates:*"
_CHANNEL_PREFIX = "session_updates:"

# 单订阅者分发队列深度: 超出丢弃(每条消息仅触发一次签名查询,无需堆积)
_QUEUE_MAX_SIZE = 8

# 重连退避(秒): 基础间隔与上限
_RECONNECT_BASE_DELAY = 1.0
_RECONNECT_MAX_DELAY = 30.0

# reader 单次 get_message 等待(秒): 兼顾消息响应延迟与停止信号感知
_READ_TIMEOUT = 1.0


class SessionPubSubPool:
    """进程级会话订阅多路复用池(单例, 见 get_session_pubsub_pool)"""

    def __init__(self) -> None:
        self._subscribers: Dict[str, List[asyncio.Queue]] = {}
        self._conn = None                     # 专用pubsub连接(不占共享池归还语义)
        self._reader_task: Optional[asyncio.Task] = None
        self._started = False
        self._stopped = False
        self._healthy = asyncio.Event()

    # ---------- 对外接口 ----------

    @property
    def healthy(self) -> bool:
        """当前多路复用连接是否可用(不可用时调用方应走直连降级)"""
        return self._healthy.is_set()

    @property
    def accepting(self) -> bool:
        """是否接受多路复用订阅

        - 未启动: 接受(subscribe时懒启动reader, 首次连接窗口由
          路由层的首次全量推送+周期兜底覆盖)
        - 已启动但连接不健康(重连窗口): 不接受, 调用方降级直连
        """
        if self._stopped:
            return False
        return (not self._started) or self._healthy.is_set()

    def subscriber_count(self, user_id: Optional[str] = None) -> int:
        """订阅统计(观测/测试用): 指定user_id返回其队列数, 否则返回全部订阅数

        Args:
            user_id: 用户 ID
        """
        if user_id is not None:
            return len(self._subscribers.get(user_id, []))
        return sum(len(qs) for qs in self._subscribers.values())

    async def subscribe(self, user_id: str) -> asyncio.Queue:
        """注册订阅者并返回其分发队列(懒启动reader)

        Args:
            user_id: 订阅用户(频道 session_updates:{user_id})

        Returns:
            该订阅者的有界队列, 每收到一条该用户频道消息即放入一个标志位
        """
        if self._stopped:
            raise RuntimeError("SessionPubSubPool已停止")

        if self._reader_task is None:
            self._started = True
            self._reader_task = asyncio.create_task(self._reader_loop())

        queue: asyncio.Queue = asyncio.Queue(maxsize=_QUEUE_MAX_SIZE)
        self._subscribers.setdefault(user_id, []).append(queue)
        logger.debug(f"SSE subscription registered: user={user_id}, current subscribers={self.subscriber_count()}")
        return queue

    async def unsubscribe(self, user_id: str, queue: asyncio.Queue) -> None:
        """反注册订阅者(SSE连接断开时调用, 幂等)

        Args:
            user_id: 用户 ID
            queue: 队列
        """
        queues = self._subscribers.get(user_id)
        if not queues:
            return
        try:
            queues.remove(queue)
        except ValueError:
            return
        if not queues:
            self._subscribers.pop(user_id, None)
        logger.debug(f"SSE subscription unregistered: user={user_id}, current subscribers={self.subscriber_count()}")

    async def shutdown(self) -> None:
        """停止reader并关闭专用连接(进程关闭时调用)"""
        self._stopped = True
        if self._reader_task is not None:
            self._reader_task.cancel()
            try:
                await self._reader_task
            except (asyncio.CancelledError, Exception):
                pass
            self._reader_task = None
        if self._conn is not None:
            try:
                await self._conn.aclose()
            except Exception:
                pass
            self._conn = None
        self._healthy.clear()

    # ---------- 内部实现 ----------

    def _dispatch(self, channel: str) -> None:
        """将频道消息分发到对应订阅者队列(满则丢弃)"""
        if not channel.startswith(_CHANNEL_PREFIX):
            return
        user_id = channel[len(_CHANNEL_PREFIX):]
        for queue in self._subscribers.get(user_id, []):
            try:
                queue.put_nowait(True)
            except asyncio.QueueFull:
                # 丢弃: 兜底轮询保证最终一致(与既有Pub/Sub消息丢失语义一致)
                pass

    async def _reader_loop(self) -> None:
        """专用连接常驻读循环: psubscribe全频道 → 分发 → 断开重连"""
        from app.infrastructure.storage.redis import get_redis

        reconnect_delay = _RECONNECT_BASE_DELAY
        while not self._stopped:
            self._conn = None
            try:
                self._conn = get_redis().client.pubsub()
                await self._conn.psubscribe(_CHANNEL_PATTERN)
                self._healthy.set()
                reconnect_delay = _RECONNECT_BASE_DELAY
                logger.info(
                    f"session subscription multiplex connection established: pattern={_CHANNEL_PATTERN}, "
                    f"current subscribers={self.subscriber_count()}"
                )

                while not self._stopped:
                    msg = await self._conn.get_message(
                        ignore_subscribe_messages=True,
                        timeout=_READ_TIMEOUT,
                    )
                    if msg and msg.get("type") == "pmessage":
                        self._dispatch(str(msg.get("channel", "")))
            except asyncio.CancelledError:
                raise
            except Exception as e:
                if self._stopped:
                    return
                logger.warning(f"session subscription multiplex connection error ({e}), reconnecting in {reconnect_delay:.0f}s")
            finally:
                self._healthy.clear()
                if self._conn is not None:
                    try:
                        await self._conn.aclose()
                    except Exception:
                        pass
                    self._conn = None

            # 指数退避重连(重连期间新订阅由调用方降级直连)
            await asyncio.sleep(reconnect_delay)
            reconnect_delay = min(reconnect_delay * 2, _RECONNECT_MAX_DELAY)


# 进程级单例(worker进程间互不影响)
_session_pubsub_pool: Optional[SessionPubSubPool] = None


def get_session_pubsub_pool() -> SessionPubSubPool:
    """获取进程级多路复用池单例"""
    global _session_pubsub_pool
    if _session_pubsub_pool is None:
        _session_pubsub_pool = SessionPubSubPool()
    return _session_pubsub_pool


def is_multiplex_enabled() -> bool:
    """多路复用开关(T1.1灰度): False时路由层走旧直连pubsub路径"""
    return get_settings().session_stream_multiplex_enabled