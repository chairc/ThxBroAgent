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

"""接口层运行期资源装配。

组合根职责：把 UoW 工厂、Redis 客户端、会话 Pub/Sub 池、本地节点桥与沙箱任务
回调管理器等基础设施能力以稳定入口提供给 `interfaces` 层，接口层不直接导入
`app.infrastructure`（由 `tests/app/test_architecture_boundaries.py` 守护）。
"""
from typing import Any

from app.infrastructure.connector.local_node_bridge import (
    bridge,
    bridge_loop_to_node as _bridge_loop_to_node,
)
from app.infrastructure.external.task_callback import RedisStreamTaskCallbackManager
from app.infrastructure.storage import postgres as _postgres
from app.infrastructure.storage import pubsub_pool as _pubsub_pool
from app.infrastructure.storage import redis as _redis


def get_uow() -> Any:
    """获取请求级 Unit of Work 实例

    Returns:
        满足 `domain.ports.storage.uow.IUnitOfWork` 的实例
    """
    return _postgres.get_uow()


def get_redis() -> Any:
    """获取 Redis 客户端单例

    Returns:
        Redis 客户端包装实例
    """
    return _redis.get_redis()


def get_session_pubsub_pool() -> Any:
    """获取会话列表 SSE 的进程级 Pub/Sub 订阅池"""
    return _pubsub_pool.get_session_pubsub_pool()


def is_multiplex_enabled() -> bool:
    """判断会话列表 SSE 是否启用多路复用订阅"""
    return _pubsub_pool.is_multiplex_enabled()


def get_local_node_bridge() -> Any:
    """获取本地节点桥接单例"""
    return bridge


async def bridge_loop_to_node(node_id: str, ws_send: Any, ws_recv: Any) -> None:
    """运行桌面连接器与本地节点之间的协议桥主循环

    Args:
        node_id: 节点标识
        ws_send: 发送帧的异步回调
        ws_recv: 接收帧的异步回调
    """
    await _bridge_loop_to_node(node_id, ws_send, ws_recv)


def create_task_callback_manager() -> Any:
    """构建沙箱异步任务回调管理器

    Returns:
        任务回调管理器实例
    """
    return RedisStreamTaskCallbackManager()
