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

"""积分额度仓储端口。"""
from datetime import datetime
from typing import List, Optional, Protocol, Tuple

from app.domain.subscription.models.credit import (
    CreditGrant,
    CreditLedgerEntry,
    TurnUsageRecord,
    TurnUsageSummary,
)


class CreditRepository(Protocol):
    """积分额度仓储协议"""

    async def list_grants(self, owner_type: str, owner_id: str) -> List[CreditGrant]:
        """查询主体的全部额度授予记录"""
        ...

    async def get_grant(self, grant_id: str) -> Optional[CreditGrant]:
        """按 ID 查询额度授予记录"""
        ...

    async def find_cycle_grant(
            self, owner_type: str, owner_id: str,
            plan_key: str, period_start: Optional[datetime] = None,
    ) -> Optional[CreditGrant]:
        """按唯一键查询周期额度授予记录"""
        ...

    async def save_grant(self, grant: CreditGrant) -> None:
        """保存额度授予记录（不存在则新建，存在则更新）"""
        ...

    async def consume_grant(self, grant_id: str, amount: float) -> bool:
        """原子条件扣减（consumed + amount <= amount 时生效并返回 True）"""
        ...

    async def list_ledger(
            self, owner_type: str, owner_id: str,
            limit: int = 20, offset: int = 0,
    ) -> Tuple[List[CreditLedgerEntry], int]:
        """分页查询流水，返回 (记录列表, 总数)"""
        ...

    async def append_ledger(self, entry: CreditLedgerEntry) -> None:
        """追加流水记录"""
        ...

    async def delete_by_owner(self, owner_type: str, owner_id: str) -> None:
        """删除主体的全部额度与流水（主体被删除时清理）"""
        ...

    async def save_turn_usage(self, record: TurnUsageRecord) -> None:
        """保存单轮 token 统计与扣费明细"""
        ...

    async def list_turn_usage(
            self, *,
            user_id: Optional[str] = None,
            org_id: Optional[str] = None,
            limit: int = 20,
            offset: int = 0,
    ) -> Tuple[List[TurnUsageRecord], int]:
        """按用户或组织维度分页查询单轮明细，返回 (记录列表, 总数)"""
        ...

    async def summarize_turn_usage(
            self, *,
            user_id: Optional[str] = None,
            org_id: Optional[str] = None,
    ) -> TurnUsageSummary:
        """按用户或组织维度汇总 token 与积分消耗"""
        ...
