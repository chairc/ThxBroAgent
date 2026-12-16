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

"""任务排程变更事件总线的Redis Pub/Sub实现

- publish: 单次publish失败仅告警(周期全量对账兜底)
- subscribe: 断线自动重连的异步迭代器
"""
import asyncio
import json
import logging
from typing import AsyncIterator

from app.domain.ports.task.change_bus import TaskChangeBus, TaskChangeEvent
from app.infrastructure.storage.redis import RedisClient

logger = logging.getLogger(__name__)

_CHANNEL = "automation:task-change"
_RECONNECT_DELAY_SECONDS = 5
_POLL_TIMEOUT_SECONDS = 1.0


class RedisTaskChangeBus(TaskChangeBus):
    """基于Redis Pub/Sub的跨副本任务变更广播"""

    def __init__(self, redis_client: RedisClient) -> None:
        self._redis = redis_client

    async def publish(self, event: TaskChangeEvent) -> None:
        """发布任务变更事件(异常降级,不阻断业务)

        Args:
            event: 事件对象
        """
        try:
            payload = json.dumps(
                {"task_id": event.task_id, "action": event.action},
                ensure_ascii=False,
            )
            await self._redis.client.publish(_CHANNEL, payload)
        except Exception as e:
            logger.warning(f"Task change event broadcast failed (relies on periodic reconciliation): {e}")

    async def subscribe(self) -> AsyncIterator[TaskChangeEvent]:
        """订阅任务变更事件;连接异常时关闭旧pubsub并重连"""
        while True:
            pubsub = self._redis.client.pubsub()
            try:
                await pubsub.subscribe(_CHANNEL)
                while True:
                    message = await pubsub.get_message(
                        ignore_subscribe_messages=True,
                        timeout=_POLL_TIMEOUT_SECONDS,
                    )
                    if not message or message.get("type") != "message":
                        continue
                    event = self._parse_event(message.get("data"))
                    if event is not None:
                        yield event
            except asyncio.CancelledError:
                raise
            except Exception as e:
                logger.warning(
                    f"Task change event subscription interrupted ({e}), reconnecting in {_RECONNECT_DELAY_SECONDS}s"
                )
                await asyncio.sleep(_RECONNECT_DELAY_SECONDS)
            finally:
                try:
                    await pubsub.unsubscribe(_CHANNEL)
                    await pubsub.aclose()
                except Exception:
                    pass

    @staticmethod
    def _parse_event(raw) -> TaskChangeEvent | None:
        """解析消息载荷(非法消息丢弃)"""
        if not isinstance(raw, str):
            return None
        try:
            data = json.loads(raw)
        except (TypeError, ValueError):
            return None
        if not isinstance(data, dict):
            return None
        task_id = str(data.get("task_id") or "").strip()
        action = str(data.get("action") or "").strip()
        if not task_id or action not in ("upsert", "delete"):
            return None
        return TaskChangeEvent(task_id=task_id, action=action)