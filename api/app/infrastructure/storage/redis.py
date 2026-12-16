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

"""Redis 客户端单例。

管理 Redis 连接池、初始化与全局访问入口。
"""
import logging
from functools import lru_cache

from redis.asyncio import Redis

from app.core.config import get_settings, Settings

logger = logging.getLogger(__name__)

# Redis连接池参数 - 针对长时间运行场景（deep_research/browser）优化
_SOCKET_TIMEOUT = 30          # 单次读写超时(秒)，避免长任务中连接被误判超时
_SOCKET_CONNECT_TIMEOUT = 10  # 建立连接超时(秒)
_HEALTH_CHECK_INTERVAL = 30   # 健康检查间隔(秒)，自动发现并重建失效连接
# T1.1后回调: 多路复用已落地(SSE订阅不再占用共享池连接),50→100
# 覆盖直连降级路径并发 + 锁/TTL/Stream等常规并发工具调用需求
_MAX_CONNECTIONS = 100
# 注：redis-py 6.0+ 默认启用 TimeoutError 重试，无需 retry_on_timeout 参数


class RedisClient:
    """Redis客户端，用于完成redis缓存连接&使用"""

    def __init__(self):
        """构造函数，完成redis客户端的创建"""
        self._client: Redis | None = None
        self._settings: Settings = get_settings()

    async def init(self) -> None:
        """完成redis客户端的初始化"""
        # 1.判断客户端是否存在，如果存在则表示已连接上，无需重复连接
        if self._client:
            logger.warning("Redis client already initialized, no need to reinitialize")
            return

        try:
            # 2.创建Redis客户端并连接（含超时/健康检查/重试配置）
            self._client = Redis(
                host=self._settings.redis_host,
                port=self._settings.redis_port,
                db=self._settings.redis_db,
                password=self._settings.redis_password,
                decode_responses=True,
                socket_timeout=_SOCKET_TIMEOUT,
                socket_connect_timeout=_SOCKET_CONNECT_TIMEOUT,
                health_check_interval=_HEALTH_CHECK_INTERVAL,
                max_connections=_MAX_CONNECTIONS,
            )

            # 3.测试连接redis缓存
            await self._client.ping()
            logger.info("Redis client initialized")
        except Exception as e:
            logger.error(f"Failed to initialize Redis client: {str(e)}")
            raise

    async def shutdown(self) -> None:
        """关闭Redis时执行的操作"""
        # 1.客户端存在则关闭客户端并提示
        if self._client is not None:
            await self._client.aclose()
            self._client = None
            logger.info("Redis client closed")

        # 2.清除缓存
        get_redis.cache_clear()

    @property
    def client(self) -> Redis:
        """只读属性，返回redis客户端"""
        if self._client is None:
            raise RuntimeError("Redis客户端未初始化，获取客户端失败")
        return self._client


@lru_cache()
def get_redis() -> RedisClient:
    """获取redis实例"""
    return RedisClient()



class RedisDeletedSessionAssets:
    """只记录待复核的文件编号，文件键与共享关系以数据库为准"""

    @staticmethod
    def _key(user_id: str) -> str:
        return f"account:deleted-session-files:{user_id}"

    async def remember(self, user_id: str, file_ids: set[str]) -> None:
        """在删除事务提交前幂等登记，失败时让调用方回滚"""
        if file_ids:
            await get_redis().client.sadd(self._key(user_id), *file_ids)

    async def load(self, user_id: str) -> set[str]:
        """读取账号仍需复核的编号"""
        return await get_redis().client.smembers(self._key(user_id))

    async def forget(self, user_id: str) -> None:
        """在账号清理提交后释放索引"""
        await get_redis().client.delete(self._key(user_id))
