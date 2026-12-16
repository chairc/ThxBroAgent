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

"""A2A 入站仓库协议（U5）

并发契约：
- `acquire_bot_lock` 使用 PG 事务级 advisory lock，把同一 Bot 的
  “查幂等键 → 计数 → 插入任务”整体串行化；锁随事务提交/回滚自动释放；
- `insert_task` 使用 `INSERT ... ON CONFLICT DO NOTHING RETURNING`，
  唯一约束只做最终兜底，不作为并发控制手段；
- 状态迁移均为条件更新（带 from_status 条件），保证超时/终态不可被覆盖。
"""
from datetime import datetime
from typing import Any, Dict, List, Optional, Protocol, Sequence, Tuple

from app.domain.a2a.models.a2a_inbound import A2AInboundClient, A2AInboundTask


class A2AInboundRepository(Protocol):
    """入站凭证与任务仓库协议"""

    # ==================== 凭证 ====================

    async def create_client(self, values: Dict[str, Any]) -> None:
        """创建入站客户端

        Args:
            values: 字段键值对
        """
        ...

    async def get_client_by_key_id(self, key_id: str) -> Optional[A2AInboundClient]:
        """按 Key ID 查询入站客户端

        Args:
            key_id: 密钥 ID
        """
        ...

    async def get_client(self, client_id: str) -> Optional[A2AInboundClient]:
        """查询入站客户端

        Args:
            client_id: 客户端 ID
        """
        ...

    async def get_secret_hash(self, client_id: str) -> str:
        """读取密钥哈希

        Args:
            client_id: 客户端 ID
        """
        ...

    async def list_clients(self, bot_id: str) -> List[A2AInboundClient]:
        """列出入站客户端

        Args:
            bot_id: Bot ID
        """
        ...

    async def impact_by_owner(
            self,
            owner_user_id: str,
            active_since: datetime,
    ) -> Dict[str, Any]:
        """统计归属方的资产影响面

        Args:
            owner_user_id: 归属用户 ID
            active_since: 参数
        """
        ...

    async def revoke_client(
            self,
            bot_id: str,
            client_id: str,
            revoked_at: datetime,
    ) -> bool:
        """吊销入站客户端

        Args:
            bot_id: Bot ID
            client_id: 客户端 ID
            revoked_at: 参数
        """
        ...

    async def revoke_active_by_bot_owner(
            self,
            owner_user_id: str,
            revoked_at: datetime,
    ) -> int:
        """吊销 Bot 归属方的活跃凭证

        Args:
            owner_user_id: 归属用户 ID
            revoked_at: 参数
        """
        ...

    async def count_by_bot_owner_grouped(
            self,
            active_since: datetime,
    ) -> List[Tuple[str, int, int]]:
        """按 Bot 归属分组统计

        Args:
            active_since: 参数
        """
        ...

    async def touch_client(self, client_id: str, used_at: datetime) -> None:
        """更新客户端最近使用时间

        Args:
            client_id: 客户端 ID
            used_at: 参数
        """
        ...

    # ==================== 任务 ====================

    async def acquire_bot_lock(self, bot_id: str, timeout_ms: int = 3000) -> None:
        """获取 Bot 级排他锁

        Args:
            bot_id: Bot ID
            timeout_ms: 参数
        """
        ...

    async def get_task(self, task_id: str) -> Optional[A2AInboundTask]:
        """查询任务

        Args:
            task_id: 任务 ID
        """
        ...

    async def get_task_by_idempotency(
            self,
            bot_id: str,
            client_id: str,
            client_message_id: str,
    ) -> Optional[A2AInboundTask]:
        """按幂等键查询任务

        Args:
            bot_id: Bot ID
            client_id: 客户端 ID
            client_message_id: 参数
        """
        ...

    async def insert_task(
            self,
            values: Dict[str, Any],
    ) -> Tuple[Optional[A2AInboundTask], bool]:
        """写入任务记录

        Args:
            values: 字段键值对
        """
        ...

    async def count_active_tasks(self, bot_id: str) -> int:
        """统计活跃任务数

        Args:
            bot_id: Bot ID
        """
        ...

    async def claim_task(
            self,
            task_id: str,
            worker_id: str,
            claimed_at: datetime,
            lease_expires_at: datetime,
    ) -> Optional[A2AInboundTask]:
        """认领任务

        Args:
            task_id: 任务 ID
            worker_id: 参数
            claimed_at: 参数
            lease_expires_at: 参数
        """
        ...

    async def renew_lease(
            self,
            task_id: str,
            worker_id: str,
            lease_expires_at: datetime,
    ) -> bool:
        """续期租约

        Args:
            task_id: 任务 ID
            worker_id: 参数
            lease_expires_at: 参数
        """
        ...

    async def list_reclaimable(
            self,
            now: datetime,
            limit: int = 50,
    ) -> List[str]:
        """列出可回收记录

        Args:
            now: 当前时间
            limit: 返回数量上限
        """
        ...

    async def set_task_session(self, task_id: str, session_id: str) -> None:
        """设置任务与会话的绑定

        Args:
            task_id: 任务 ID
            session_id: 会话 ID
        """
        ...

    async def finish_task(
            self,
            task_id: str,
            to_status: str,
            finished_at: datetime,
            result_text: Optional[str] = None,
            error_code: Optional[str] = None,
            error_message: Optional[str] = None,
            from_statuses: Sequence[str] = ("running",),
            claimed_by: Optional[str] = None,
    ) -> bool:
        """结束任务

        Args:
            task_id: 任务 ID
            to_status: 参数
            finished_at: 参数
            result_text: 参数
            error_code: 参数
            error_message: 参数
            from_statuses: 参数
            claimed_by: 参数
        """
        ...

    async def purge_terminal_tasks(self, before: datetime) -> int:
        """清理终态任务

        Args:
            before: 参数
        """
        ...

    async def expire_overdue_tasks(
            self,
            created_before: datetime,
            finished_at: datetime,
            error_code: str,
            error_message: str,
    ) -> int:
        """使逾期任务过期

        Args:
            created_before: 参数
            finished_at: 参数
            error_code: 参数
            error_message: 参数
        """
        ...
