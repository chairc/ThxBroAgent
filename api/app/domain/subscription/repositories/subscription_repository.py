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

"""订阅计划与订阅仓储端口。

计划读取面向管理端与权益解析；订阅写入只允许"同一主体一条 active"。
"""
from typing import Dict, List, Optional, Protocol

from app.domain.subscription.models.plan import Plan, Subscription


class SubscriptionRepository(Protocol):
    """订阅仓储协议"""

    async def list_plans(self) -> List[Plan]:
        """查询全部计划（含权益，按 rank 升序）"""
        ...

    async def get_plan(self, plan_key: str) -> Optional[Plan]:
        """按 key 查询计划（含权益）

        Args:
            plan_key: 计划标识
        """
        ...

    async def get_default_plan(self) -> Optional[Plan]:
        """查询默认计划（is_default=true）"""
        ...

    async def save_plan(self, plan: Plan) -> None:
        """保存计划（不存在则新建，权益全量覆盖）

        Args:
            plan: 计划对象
        """
        ...

    async def delete_plan(self, plan_key: str) -> None:
        """删除计划（权益由外键级联删除）

        Args:
            plan_key: 计划标识
        """
        ...

    async def count_plan_subscriptions(self, plan_key: str) -> int:
        """统计引用某计划的订阅记录数（含历史记录）

        Args:
            plan_key: 计划标识
        """
        ...

    async def get_active_subscription(
        self, subject_type: str, subject_id: str,
    ) -> Optional[Subscription]:
        """查询主体当前生效订阅

        Args:
            subject_type: 主体类型（user/org）
            subject_id: 主体 ID
        """
        ...

    async def list_active_plan_keys(
        self, subject_type: str, subject_ids: List[str],
    ) -> Dict[str, str]:
        """批量查询主体的生效计划

        Args:
            subject_type: 主体类型（user/org）
            subject_ids: 主体 ID 列表
        """
        ...

    async def save_subscription(self, subscription: Subscription) -> None:
        """保存订阅（同主体旧 active 记录置为 canceled）

        Args:
            subscription: 订阅对象
        """
        ...

    async def list_active_subject_types(self, plan_key: str) -> List[str]:
        """查询引用某计划的生效订阅主体类型（去重）

        Args:
            plan_key: 计划标识
        """
        ...

    async def delete_by_subject(self, subject_type: str, subject_id: str) -> None:
        """删除主体的全部订阅记录（含历史；用于主体被删除时清理）

        Args:
            subject_type: 主体类型（user/org）
            subject_id: 主体 ID
        """
        ...
