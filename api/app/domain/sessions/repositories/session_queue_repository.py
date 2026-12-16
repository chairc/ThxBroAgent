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

"""会话排队消息仓储协议

跨副本唯一执行权由 `claim_next` 的原子 UPDATE 保证, 不依赖 Redis。
"""
from datetime import datetime
from typing import List, Optional, Protocol

from app.domain.sessions.models.session_queue import QueuedMessage, QueuedMessageStatus


class SessionQueueRepository(Protocol):
    """排队消息仓储协议"""

    async def enqueue(
            self,
            item: QueuedMessage,
            max_per_session: int,
            max_per_user: int,
            max_total: int,
    ) -> QueuedMessage:
        """将消息加入会话队列

        Args:
            item: 排队消息
            max_per_session: 单会话排队上限
            max_per_user: 单用户排队上限
            max_total: 全局排队上限
        """
        ...

    async def claim_next(
            self, session_id: str, owner: str, lease_seconds: int,
    ) -> Optional[QueuedMessage]:
        """认领会话队首的排队消息

        Args:
            session_id: 会话 ID
            owner: 认领方标识
            lease_seconds: 租约时长（秒）
        """
        ...

    async def list_dispatchable_sessions(self, limit: int) -> List[str]:
        """列出当前可派发的会话

        Args:
            limit: 返回数量上限
        """
        ...

    async def get_by_id(self, item_id: str) -> Optional[QueuedMessage]:
        """按 ID 查询排队消息

        Args:
            item_id: 排队消息 ID
        """
        ...

    async def mark_running(self, item_id: str, session_id: str) -> bool:
        """把认领项置为运行中

        Args:
            item_id: 排队消息 ID
            session_id: 会话 ID
        """
        ...

    async def mark_terminal(
            self,
            item_id: str,
            status: QueuedMessageStatus,
            last_error: Optional[str] = None,
    ) -> bool:
        """把排队消息置为终态

        Args:
            item_id: 排队消息 ID
            status: 目标状态
            last_error: 最后一次错误信息
        """
        ...

    async def release_claim(
            self, item_id: str, delay_seconds: int, error: Optional[str] = None,
    ) -> None:
        """把认领项回队并设置退避

        Args:
            item_id: 排队消息 ID
            delay_seconds: 回队延迟秒数
            error: 错误信息
        """
        ...

    async def cancel(self, item_id: str, session_id: str, user_id: str) -> str:
        """取消单条排队消息

        Args:
            item_id: 排队消息 ID
            session_id: 会话 ID
            user_id: 用户 ID
        """
        ...

    async def cancel_session(self, session_id: str) -> int:
        """取消会话下的全部排队消息

        Args:
            session_id: 会话 ID
        """
        ...

    async def expire_older_than(self, cutoff: datetime, limit: int = 200) -> List[QueuedMessage]:
        """使超时的排队消息过期

        Args:
            cutoff: 时间截止点
            limit: 返回数量上限
        """
        ...

    async def recover_expired_leases(
            self,
            now: datetime,
            max_attempts: int,
            running_grace_seconds: int = 120,
            limit: int = 200,
    ) -> List[QueuedMessage]:
        """回收租约过期的排队消息

        Args:
            now: 当前时间
            max_attempts: 最大重试次数
            running_grace_seconds: 运行中状态的宽限期（秒）
            limit: 返回数量上限
        """
        ...

    async def position_of(self, item_id: str) -> int:
        """查询排队消息在会话队列中的位置

        Args:
            item_id: 排队消息 ID
        """
        ...

    async def list_queued(self, session_id: str, user_id: str, limit: int = 50) -> List[QueuedMessage]:
        """列出会话下排队中的消息

        Args:
            session_id: 会话 ID
            user_id: 用户 ID
            limit: 返回数量上限
        """
        ...

    async def has_pending(self, session_id: str) -> bool:
        """判断会话是否还有待处理排队消息

        Args:
            session_id: 会话 ID
        """
        ...

    async def purge_terminal(self, cutoff: datetime, limit: int = 200) -> int:
        """清理终态排队消息

        Args:
            cutoff: 时间截止点
            limit: 返回数量上限
        """
        ...

    async def active_total(self) -> int:
        """统计活跃排队消息总数
        """
        ...
