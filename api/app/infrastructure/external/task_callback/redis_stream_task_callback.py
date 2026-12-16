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

"""基于 Redis Stream 的异步任务回调通知实现()

设计:
- 每个注册的任务对应一个独立的 Redis Stream `task:callback:{task_id}`
- notify() 通过 xadd 推送一条完成事件到 stream
- wait() 通过 xread 阻塞读取完成事件(支持 timeout)
- cancel() 通过 delete 清理 stream
- stream maxlen=10,避免异常重复 notify 导致内存泄漏

为何不复用 RedisStreamMessageQueue:
- MessageQueue 设计为通用消息队列(put/get/pop/clear),无 notify/wait 语义
- TaskCallbackManager 是单向通知模型(register→notify→wait),语义更聚焦
- 独立实现便于后续扩展(如多订阅者、过滤器等)
"""
import asyncio
import json
import logging
from typing import Any, Optional, Dict

from app.domain.ports.task.callback import TaskCallbackManager
from app.infrastructure.storage.redis import get_redis

logger = logging.getLogger(__name__)

# 回调 stream 最大保留消息数(防止异常重复 notify 导致内存泄漏)
_CALLBACK_STREAM_MAX_LENGTH = 10

# 注册痕迹 key TTL(秒): 覆盖最长任务生命周期 + 多轮 task_wait(600s/轮)
# 任务完成/取消时主动删除;TTL 仅兜底极端场景(如 api 崩溃未走清理)
_REG_KEY_TTL_SECONDS = 24 * 3600

# 回调 stream TTL(秒,T2.2): notify后未被wait消费的流到期自动清理,
# 防止静默流累积;wait消费路径已有显式清理
_STREAM_TTL_SECONDS = 7200

# wait() 内部 xread 的单次阻塞时长(毫秒)
# 选择 1000ms 平衡响应延迟与 CPU 开销:
# - 过短(如100ms): CPU 占用高,无意义轮询
# - 过长(如30000ms): timeout 精度差,任务完成后可能多等待最长30s
_WAIT_BLOCK_MS = 1000


class RedisStreamTaskCallbackManager(TaskCallbackManager):
    """基于 Redis Stream 的异步任务回调通知实现"""

    def __init__(self) -> None:
        """构造函数,复用全局 Redis 客户端"""
        self._redis = get_redis()

    def _stream_name(self, task_id: str) -> str:
        """构建回调 stream 名"""
        return f"task:callback:{task_id}"

    def _reg_key(self, task_id: str) -> str:
        """构建注册痕迹 key 名(供 is_registered 快速判存)"""
        return f"task:callback:reg:{task_id}"

    async def register(self, task_id: str) -> None:
        """注册异步任务回调

        幂等操作:写入注册痕迹 key(带 TTL),供 is_registered 区分
        "任务执行中"与"task_id 从未注册"(次生发现#1: 防 LLM 对编造的
        task_id 死等)。stream 本身在首次 notify 时由 xadd 自动创建。

        Args:
            task_id: 任务 ID
        """
        if not task_id:
            logger.warning("Failed to register task callback: task_id is empty")
            return
        try:
            await self._redis.client.set(
                self._reg_key(task_id), "1", ex=_REG_KEY_TTL_SECONDS
            )
        except Exception as e:
            # 注册痕迹写入失败不阻断任务启动(降级为超时语义,与旧行为一致)
            logger.warning(f"Failed to write task registration marker (degraded to timeout semantics): task_id={task_id}, error={e}")
        logger.info(f"Registered task callback: task_id={task_id}")

    async def is_registered(self, task_id: str) -> bool:
        """查询任务是否已注册(基于注册痕迹 key)

        Args:
            task_id: 任务 ID
        """
        if not task_id:
            return False
        try:
            return bool(await self._redis.client.exists(self._reg_key(task_id)))
        except Exception as e:
            # Redis 异常时保守返回 True(维持超时语义,不误杀真实任务)
            logger.warning(f"Error querying task registration marker (conservatively treated as registered): task_id={task_id}, error={e}")
            return True

    async def peek(self, task_id: str) -> Optional[Dict[str, Any]]:
        """非消费式查看任务是否已完成(E3快路径,只读不清理回调流)

        Args:
            task_id: 任务 ID
        """
        if not task_id:
            return None
        try:
            existing = await self._redis.client.xrange(
                self._stream_name(task_id), "-", "+", count=1,
            )
            if not existing:
                return None
            _, data = existing[0]
            payload_str = data.get("data") if isinstance(data, dict) else None
            if not payload_str:
                return None
            try:
                return json.loads(payload_str)
            except Exception as e:
                logger.warning(f"Failed to parse task callback payload in peek: task_id={task_id}, error={e}")
                return None
        except Exception as e:
            # Redis 异常按未完成处理(调用方走既有等待语义,不引入新故障面)
            logger.warning(f"peek task callback error (treated as incomplete): task_id={task_id}, error={e}")
            return None

    async def notify(self, task_id: str, payload: Dict[str, Any]) -> bool:
        """通知异步任务完成

        通过 xadd 推送完成事件到回调 stream,等待中的 wait() 会被唤醒。

        Args:
            task_id: 任务 ID
            payload: 载荷数据
        """
        if not task_id:
            logger.warning("Failed to notify task callback: task_id is empty")
            return False
        try:
            stream_name = self._stream_name(task_id)
            await self._redis.client.xadd(
                stream_name,
                {"data": json.dumps(payload, ensure_ascii=False)},
                maxlen=_CALLBACK_STREAM_MAX_LENGTH,
                approximate=True,
            )
            # T2.2: 未被消费的流TTL兜底清理(失败不阻断通知)
            try:
                await self._redis.client.expire(stream_name, _STREAM_TTL_SECONDS)
            except Exception as ttl_err:
                logger.debug(f"Failed to refresh TTL for callback stream [{stream_name}] (non-blocking): {ttl_err}")
            logger.info(
                f"Task callback notification pushed: task_id={task_id}, success={payload.get('success')}"
            )
            return True
        except Exception as e:
            logger.error(f"Failed to push task callback notification: task_id={task_id}, error={str(e)}")
            return False

    async def wait(self, task_id: str, timeout: float) -> Optional[Dict[str, Any]]:
        """等待异步任务完成

        阻塞当前协程直到任务完成或超时。
        实现细节:
        - timeout<=0: 不等待,立即返回 None
        - 内部循环 xread 阻塞 _WAIT_BLOCK_MS,累计耗时不超过 timeout
        - 读到完成事件后立即返回 payload,并清理 stream
        - 超时返回 None,但不清理 stream(任务可能在稍后完成)

        Args:
            task_id: 任务 ID
            timeout: 超时时间
        """
        if not task_id:
            logger.warning("Failed to wait for task callback: task_id is empty")
            return None
        if timeout <= 0:
            return None

        stream_name = self._stream_name(task_id)
        deadline = asyncio.get_event_loop().time() + timeout

        # 先检查 stream 是否已有完成事件(任务可能在 wait 前就已完成)
        existing = await self._redis.client.xrange(stream_name, "-", "+", count=1)
        if existing:
            _, data = existing[0]
            payload_str = data.get("data") if isinstance(data, dict) else None
            if payload_str:
                try:
                    payload = json.loads(payload_str)
                    logger.info(
                        f"Task callback hit existing event: task_id={task_id}, "
                        f"success={payload.get('success')}"
                    )
                    await self._cleanup_stream(stream_name)
                    return payload
                except Exception as e:
                    logger.warning(f"Failed to parse task callback payload: task_id={task_id}, error={e}")

        # 循环阻塞读取,直到完成事件或超时
        while True:
            now = asyncio.get_event_loop().time()
            if now >= deadline:
                logger.info(f"Timed out waiting for task callback: task_id={task_id}, timeout={timeout}s")
                return None

            # 单次阻塞时长不超过剩余等待时间
            remaining_ms = int((deadline - now) * 1000)
            block_ms = min(_WAIT_BLOCK_MS, remaining_ms)
            if block_ms <= 0:
                return None

            try:
                messages = await self._redis.client.xread(
                    {stream_name: "$"},  # 仅消费新到达的消息
                    count=1,
                    block=block_ms,
                )
            except Exception as e:
                logger.warning(
                    f"Exception in task callback xread while waiting (continuing to wait): task_id={task_id}, error={e}"
                )
                await asyncio.sleep(0.1)
                continue

            if not messages:
                continue

            stream_messages = messages[0][1]
            if not stream_messages:
                continue

            _, data = stream_messages[0]
            payload_str = data.get("data") if isinstance(data, dict) else None
            if not payload_str:
                continue

            try:
                payload = json.loads(payload_str)
                logger.info(
                    f"Task callback received: task_id={task_id}, "
                    f"success={payload.get('success')}"
                )
                await self._cleanup_stream(stream_name)
                return payload
            except Exception as e:
                logger.warning(f"Failed to parse task callback payload: task_id={task_id}, error={e}")
                continue

    async def cancel(self, task_id: str) -> None:
        """取消任务回调,清理 stream

        幂等操作:stream 不存在时静默返回。

        Args:
            task_id: 任务 ID
        """
        if not task_id:
            return
        stream_name = self._stream_name(task_id)
        await self._cleanup_stream(stream_name)
        logger.info(f"Task callback cancelled: task_id={task_id}")

    async def _cleanup_stream(self, stream_name: str) -> None:
        """清理指定回调 stream 及其注册痕迹 key

        任务完成(wait 消费)/取消时调用;后续对同 task_id 的 task_wait
        将命中 is_registered=False 的"任务不存在"快速失败分支。
        """
        try:
            await self._redis.client.delete(stream_name)
            # 从 stream 名反推注册 key(task:callback:{id} → task:callback:reg:{id})
            if stream_name.startswith("task:callback:"):
                await self._redis.client.delete(f"task:callback:reg:{stream_name[len('task:callback:'):]}")
        except Exception as e:
            logger.warning(f"Failed to clean up callback stream: stream={stream_name}, error={e}")