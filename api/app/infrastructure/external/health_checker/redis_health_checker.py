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

"""Redis 健康检查实现。

通过 PING 探测缓存连通性并返回状态。
"""
import logging

from app.domain.ports.health.health_checker import HealthChecker
from app.domain.status.models.health_status import HealthStatus
from app.infrastructure.storage.redis import RedisClient

logger = logging.getLogger(__name__)


class RedisHealthChecker(HealthChecker):
    """Redis健康检查器"""

    def __init__(self, redis_client: RedisClient) -> None:
        self._redis_client = redis_client

    async def check(self) -> HealthStatus:
        """检查 Redis 连接健康状态
        """
        try:
            if await self._redis_client.client.ping():
                return HealthStatus(service="redis", status="ok")
            else:
                return HealthStatus(service="redis", status="error", details="Redis服务Ping失败")
        except Exception as e:
            logger.error(f"Redis health check failed: {str(e)}")
            return HealthStatus(
                service="redis",
                status="error",
                details=str(e),
            )