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

"""A2A 入站限流 Mixin。

客户端级固定窗口（Redis 优先）与进程内令牌桶兜底；Redis 操作受端到端
总预算约束，超预算/不可用时降级并保留既有告警与指标语义。
"""
from __future__ import annotations

import asyncio
import logging
import time

from app.application.a2a.base import (
    A2AInboundError,
    _LOCAL_BUCKET_IDLE_SECONDS,
    _LOCAL_BUCKET_PRUNE_THRESHOLD,
)
from app.core.i18n import localized
from app.core.config import get_settings
from app.core.metrics import observe_a2a_rate_limit_fallback

logger = logging.getLogger(__name__)


class A2ARateLimitMixin:
    """入站客户端级限流"""

    async def _check_rate_limit(self, client_id: str) -> None:
        """客户端级限流：Redis 固定窗口优先，故障时退到进程内令牌桶

        边界说明：
        - Redis 可用时以 Redis 计数为准（多副本一致）；
        - 入站路径上的 Redis 操作受端到端总预算约束（INCR+EXPIRE 共用一个
          deadline）：依赖变慢/超时时立即降级，请求线程不会被 10s 连接超时
          与重试链拖住；
        - Redis 不可用/超预算/未配置时，不能无限放行，改用本进程令牌桶
          （近似限流）：多副本各自独立计数，集群整体上限约为
          “单副本阈值 × 副本数”，这是可用性优先下的已知近似；
        - 降级会递增 `a2a_inbound_rate_limit_fallback_total{reason=...}`，
          其中 budget_exceeded 明确区分“超预算降级”与“未配置”。
        """
        limit = get_settings().a2a_inbound_rate_limit_per_minute
        if limit <= 0:
            return
        if self._redis is None:
            self._enforce_local_rate_limit(client_id, "redis_not_configured")
            return
        budget = max(float(get_settings().a2a_inbound_redis_budget_seconds), 0.0)
        deadline = time.monotonic() + budget
        minute = int(time.time() // 60)
        key = f"a2a:inbound:rl:{client_id}:{minute}"
        try:
            count = int(await self._redis_within_budget(
                lambda: self._redis.incr(key), deadline,
            ))
            if count == 1:
                await self._redis_within_budget(
                    lambda: self._redis.expire(key, 65), deadline,
                )
            if count > limit:
                raise A2AInboundError(
                    429, "A2A_RATE_LIMITED",
                    localized("Too many requests; retry later"), retryable=True,
                )
        except A2AInboundError:
            raise
        except (asyncio.TimeoutError, TimeoutError):
            logger.warning(
                "inbound rate limit Redis exceeded end-to-end budget (%.2fs), degrading to in-process fallback", budget,
            )
            self._enforce_local_rate_limit(client_id, "budget_exceeded")
        except Exception as exc:
            logger.warning("inbound rate limit Redis unavailable, degrading to in-process fallback: %s", exc)
            self._enforce_local_rate_limit(client_id, "redis_unavailable")

    async def _redis_within_budget(self, operation, deadline: float):
        """在入站总预算内执行一次 Redis 操作（超预算抛 TimeoutError）

        operation 用可调用对象而非协程：deadline 已过时不会创建无人 await
        的协程对象（避免 RuntimeWarning: coroutine was never awaited）。
        """
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise asyncio.TimeoutError
        return await asyncio.wait_for(operation(), timeout=remaining)

    def _enforce_local_rate_limit(self, client_id: str, reason: str) -> None:
        """进程内令牌桶兜底：容量 = fallback 每分钟上限，按秒匀速补充"""
        observe_a2a_rate_limit_fallback(reason)
        capacity = max(
            1, get_settings().a2a_inbound_fallback_rate_limit_per_minute,
        )
        now = time.monotonic()
        bucket = self._local_buckets.get(client_id)
        if bucket is None:
            self._local_buckets[client_id] = [float(capacity - 1), now]
            self._prune_local_buckets(now)
            return
        tokens = min(
            float(capacity),
            bucket[0] + (now - bucket[1]) * (capacity / 60.0),
        )
        if tokens < 1.0:
            bucket[0] = tokens
            bucket[1] = now
            raise A2AInboundError(
                429, "A2A_RATE_LIMITED",
                localized("Too many requests; retry later"), retryable=True,
            )
        bucket[0] = tokens - 1.0
        bucket[1] = now

    def _prune_local_buckets(self, now: float) -> None:
        if len(self._local_buckets) <= _LOCAL_BUCKET_PRUNE_THRESHOLD:
            return
        stale = [
            key for key, bucket in self._local_buckets.items()
            if now - bucket[1] > _LOCAL_BUCKET_IDLE_SECONDS
        ]
        for key in stale:
            self._local_buckets.pop(key, None)
