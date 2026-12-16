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

"""Redis Stream 消息队列实现。

实现消息队列端口的生产、消费与确认语义。
"""
import asyncio
import logging
import re
import uuid
from typing import Any, Tuple, Optional, Callable, TypeVar

from redis.exceptions import TimeoutError as RedisTimeoutError

from app.domain.ports.task.message_queue import MessageQueue
from app.infrastructure.storage.redis import get_redis

logger = logging.getLogger(__name__)

T = TypeVar("T")

# Redis操作重试参数 - 针对长运行场景（browser/deep_research）的瞬时超时
_RETRY_MAX_ATTEMPTS = 3   # 最大重试次数（含首次）
_RETRY_DELAY = 1.0        # 重试间隔（秒）

# Redis Stream ID格式: "timestamp-sequence" (纯数字-纯数字), 如 "1786500050549-0"
# SSE断连恢复时Last-Event-ID可能为UUID格式(event.id), 透传到XREAD会触发
# "Invalid stream ID specified as stream command argument"错误。
# 此正则用于校验start_id格式合法性, 非法格式兜底为'$'避免Redis报错。
_STREAM_ID_PATTERN = re.compile(r'^\d+-\d+$')


class RedisStreamMessageQueue(MessageQueue):
    """基于RedisStream的消息队列"""

    STREAM_MAX_LENGTH = 1000  # 每个Stream最大保留消息数，防止Redis内存无限增长
    # Stream TTL(秒,T2.2): maxlen只限单流条数,不限流总数;任务输出流在
    # 任务结束/取消后无人清理会永久残留。TTL兜底自动过期,活跃流随写入滑动续期。
    STREAM_TTL_SECONDS = 7200

    def __init__(self, stream_name: str) -> None:
        """构造函数，完成Redis-Stream的初始化，涵盖名字、锁的时间"""
        self._stream_name = stream_name
        self._redis = get_redis()
        self._lock_expire_seconds = 10

    async def _retry_redis_op(self, op: Callable, op_name: str, *args, **kwargs) -> Any:
        """执行Redis操作，遇到TimeoutError时自动重试

        长运行场景（browser/deep_research >90s）中Redis连接可能因事件循环
        繁忙而瞬时超时，重试可避免单次超时导致整个会话失败。
        """
        last_error = None
        for attempt in range(_RETRY_MAX_ATTEMPTS):
            try:
                return await op(*args, **kwargs)
            except RedisTimeoutError as e:
                last_error = e
                if attempt < _RETRY_MAX_ATTEMPTS - 1:
                    logger.warning(
                        f"Redis operation [{op_name}] timed out, attempt {attempt + 1}/{_RETRY_MAX_ATTEMPTS}, "
                        f"retrying in {_RETRY_DELAY}s: {str(e)}"
                    )
                    await asyncio.sleep(_RETRY_DELAY)
                else:
                    logger.error(f"Redis operation [{op_name}] still timed out after {_RETRY_MAX_ATTEMPTS} retries: {str(e)}")
        raise last_error

    async def _acquire_lock(self, lock_key: str, timeout_seconds: int = 5) -> Optional[str]:
        """根据传递的lock键构建一个分布式锁"""
        # 1.创建锁对应的值
        lock_value = str(uuid.uuid4())
        end_time = timeout_seconds

        # 2.使用end_time构建一个循环
        while end_time > 0:
            # 3.使用redis的set方法，将lock_key和lock_value存储到redis中，并且设置过期时间
            result = await self._redis.client.set(
                lock_key,
                lock_value,
                nx=True,  # 如果值存在则不设置，否则进行设置
                ex=self._lock_expire_seconds,
            )

            # 4.如果设置成功，则返回锁的值
            if result:
                return lock_value

            # 5.睡眠指定时间并且将end_time递减
            await asyncio.sleep(0.1)
            end_time -= 0.1

        return None

    async def _release_lock(self, lock_key: str, lock_value: str) -> bool:
        """根据传递的lock_key+lock_value释放分布式锁"""
        # 1.构建一段redis的脚本用于释放分布式锁
        release_script = """
        if redis.call("GET", KEYS[1]) == ARGV[1] then
            return redis.call("DEL", KEYS[1])
        else
            return 0
        end
        """

        try:
            # 2.注册脚本
            script = self._redis.client.register_script(release_script)

            # 3.执行脚本并传递keys+args释放分布式锁
            result = await script(keys=[lock_key], args=[lock_value])

            return result == 1
        except Exception:
            return False

    async def put(self, message: Any) -> str:
        """往redis-stream中添加一条消息并返回id

        Args:
            message: 消息内容
        """
        logger.debug(f"Adding a message to queue [{self._stream_name}]: {message}")

        message_id = await self._retry_redis_op(
            self._redis.client.xadd,
            "xadd",
            self._stream_name,
            {"data": message},
            maxlen=self.STREAM_MAX_LENGTH,
            approximate=True,
        )
        await self._refresh_stream_ttl()
        return message_id

    async def _refresh_stream_ttl(self) -> None:
        """续写流TTL(T2.2): 活跃流滑动续期,静默流到期自动清理

        失败不阻断写入(仅损失清理时机,maxlen仍兜底单流上限)。
        """
        try:
            await self._redis.client.expire(
                self._stream_name, self.STREAM_TTL_SECONDS,
            )
        except Exception as e:
            logger.debug(f"Failed to refresh TTL for stream [{self._stream_name}] (non-blocking): {e}")

    async def get(self, start_id: str = None, block_ms: int = None) -> Tuple[str, Any]:
        """从redis-stream获取一条数据

        start_id语义约定:
        - None/空串/纯空白: 默认只消费新到达的消息(等价于'$')，避免重读流头部历史事件
        - '0'/'0-0': 显式从流头部读取(用于历史回放)
        - 具体id: 从该id之后读取(用于断点续传)

        Args:
            start_id: 起始 ID
            block_ms: 阻塞毫秒数
        """
        logger.debug(f"Getting a message from queue [{self._stream_name}]: {start_id}")

        # 空值/空白start_id统一兜底为'$'(防御性清洗)
        # 根因: 前端SSE重连时Last-Event-ID可能为空字符串,原样透传xread会触发
        # "Invalid stream ID"错误。仅None兜底不够,空串/纯空白同样需兜底。
        if not start_id or not start_id.strip():
            start_id = '$'

        # 非法stream ID格式兜底(防御性清洗)
        # Redis Stream ID格式为"timestamp-sequence"(纯数字-纯数字),如"1786500050549-0"。
        # SSE断连恢复时Last-Event-ID可能为UUID格式(event.id,如"493736b0-..."),
        # UUID透传到XREAD会触发"Invalid stream ID"错误。
        # '$'表示只读新消息,'0-0'/'数字-数字'为合法ID,其他格式兜底为'$'。
        if start_id != '$' and not _STREAM_ID_PATTERN.match(start_id):
            logger.warning(f"Stream [{self._stream_name}] received invalid start_id [{start_id}], falling back to '$'")
            start_id = '$'

        # 2.从redis流中获取一条数据（含超时重试）
        messages = await self._retry_redis_op(
            self._redis.client.xread,
            "xread",
            {self._stream_name: start_id},
            count=1,
            block=block_ms,
        )

        # 3.检查messages是否存在
        if not messages:
            return None, None

        # 4.从消息列表中取出对应的消息数据
        stream_messages = messages[0][1]
        if not stream_messages:
            return None, None

        # 5.提取id和数据
        message_id, message_data = stream_messages[0]

        try:
            return message_id, message_data.get("data")
        except Exception as e:
            logger.error(f"Failed to get data from queue [{self._stream_name}]: {str(e)}")
            return None, None

    async def pop(self) -> Tuple[str, Any]:
        """从消息队列中获取第一条消息并删除"""
        # 1.记录日志
        logger.debug(f"Popping the first message from queue [{self._stream_name}]")
        lock_key = f"lock:{self._stream_name}:pop"

        # 2.构建分布式锁，如果分布式锁创建失败则返回None
        lock_value = await self._acquire_lock(lock_key)
        if not lock_value:
            return None, None

        try:
            # 3.从redis流中获取第一条消息
            messages = await self._redis.client.xrange(self._stream_name, "-", "+", count=1)
            if not messages:
                return None, None

            # 4.取出消息id和消息
            message_id, message_data = messages[0]

            # 5.删除消息队列中的message数据
            await self._redis.client.xdel(self._stream_name, message_id)

            return message_id, message_data.get("data")
        except Exception as e:
            logger.error(f"Error parsing queue [{self._stream_name}]: {str(e)}")
            return None
        finally:
            await self._release_lock(lock_key, lock_value)

    async def clear(self) -> None:
        """清除redis-stream中的所有消息"""
        await self._redis.client.xtrim(self._stream_name, 0)

    async def is_empty(self) -> bool:
        """检查redis-stream是否为空"""
        return await self.size() == 0

    async def size(self) -> int:
        """获取redis-stream的长度"""
        return await self._redis.client.xlen(self._stream_name)

    async def delete_message(self, message_id: str) -> bool:
        """根据传递的消息id从redis-stream删除数据

        Args:
            message_id: 消息 ID
        """
        try:
            await self._redis.client.xdel(self._stream_name, message_id)
            return True
        except Exception:
            return False