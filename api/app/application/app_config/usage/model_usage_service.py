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

"""模型用量、配额与审计应用服务。

官方模型按「每日请求次数 + 每日 token」双上限预检（任一超限即拒），
个人模型不限量但仍计量；审计保留 30 天，由启动巡检任务清理。
"""
import logging
from datetime import date, datetime
from typing import Callable, List, Literal, Optional, Tuple
from zoneinfo import ZoneInfo

from app.application.errors.exceptions import ModelQuotaExceededError
from app.core.i18n import localized
from app.domain.app_config.models.llm_model import (
    ModelCallAudit,
    ModelScope,
    ModelUsageRow,
    ModelUsageSnapshot,
)
from app.domain.ports.storage.uow import IUnitOfWork

logger = logging.getLogger(__name__)

# 用量按天归属时区：与产品主要用户群一致，避免 UTC 跨日错位
USAGE_TIMEZONE = ZoneInfo("Asia/Shanghai")


def usage_today() -> date:
    """返回用量统计归属日期"""
    return datetime.now(USAGE_TIMEZONE).date()


class ModelUsageService:
    """模型用量与配额服务"""

    def __init__(self, uow_factory: Callable[[], IUnitOfWork]) -> None:
        """构造函数

        Args:
            uow_factory: UoW 工厂
        """
        self._uow_factory = uow_factory

    async def precheck(
            self,
            user_id: str,
            model_id: str,
            model_name: str,
            scope: ModelScope,
            daily_request_limit: int,
            daily_token_limit: int,
    ) -> None:
        """官方模型配额预检（额度为 0 表示该项不限）

        Args:
            user_id: 用户 ID
            model_id: 模型 ID
            model_name: 模型名（审计快照）
            scope: 模型归属
            daily_request_limit: 每日请求上限
            daily_token_limit: 每日 token 上限

        Raises:
            ModelQuotaExceededError: 任一配额耗尽
        """
        if scope is not ModelScope.OFFICIAL:
            return
        if daily_request_limit <= 0 and daily_token_limit <= 0:
            return
        async with self._uow_factory() as uow:
            snapshot = await uow.llm_usage.get_snapshot(user_id, model_id, usage_today())
        if daily_request_limit > 0 and snapshot.request_count >= daily_request_limit:
            raise ModelQuotaExceededError(
                localized("Daily request quota for this model is exhausted"),
                model_id=model_id,
                model_name=model_name,
                scope=scope,
            )
        if daily_token_limit > 0 and snapshot.total_tokens >= daily_token_limit:
            raise ModelQuotaExceededError(
                localized("Daily token quota for this model is exhausted"),
                model_id=model_id,
                model_name=model_name,
                scope=scope,
            )

    async def current_snapshot(self, user_id: str, model_id: str) -> ModelUsageSnapshot:
        """读取今日用量（供界面展示与测试使用）

        Args:
            user_id: 用户 ID
            model_id: 模型 ID
        """
        async with self._uow_factory() as uow:
            return await uow.llm_usage.get_snapshot(user_id, model_id, usage_today())

    async def record(
            self,
            user_id: str,
            model_id: str,
            request_count: int,
            prompt_tokens: int,
            completion_tokens: int,
    ) -> None:
        """累加当日用量

        Args:
            user_id: 用户 ID
            model_id: 模型 ID
            request_count: 请求次数
            prompt_tokens: 输入 token
            completion_tokens: 输出 token
        """
        if request_count <= 0 and prompt_tokens <= 0 and completion_tokens <= 0:
            return
        async with self._uow_factory() as uow:
            await uow.llm_usage.add_usage(
                user_id, model_id, usage_today(),
                request_count, prompt_tokens, completion_tokens,
            )

    async def record_audit(self, entry: ModelCallAudit) -> None:
        """写入调用审计

        Args:
            entry: 审计条目
        """
        async with self._uow_factory() as uow:
            await uow.llm_usage.add_audit(entry)

    async def aggregate(
            self, from_date: date, to_date: date,
            group_by: Literal["model", "user", "day"] = "model",
    ) -> List[ModelUsageRow]:
        """按维度聚合用量

        Args:
            from_date: 起始日期（含）
            to_date: 结束日期（含）
            group_by: 分组维度
        """
        async with self._uow_factory() as uow:
            return await uow.llm_usage.aggregate(from_date, to_date, group_by)

    async def list_audit(
            self,
            from_dt: Optional[datetime],
            to_dt: Optional[datetime],
            model_id: Optional[str],
            user_id: Optional[str],
            offset: int = 0,
            limit: int = 50,
    ) -> Tuple[List[ModelCallAudit], int]:
        """分页查询调用审计

        Args:
            from_dt: 起始时间
            to_dt: 结束时间
            model_id: 模型 ID 过滤
            user_id: 用户 ID 过滤
            offset: 偏移量
            limit: 返回上限
        """
        async with self._uow_factory() as uow:
            return await uow.llm_usage.list_audit(
                from_dt, to_dt, model_id, user_id, offset, limit,
            )

    async def cleanup_audit(self, before: datetime) -> int:
        """删除过期审计

        Args:
            before: 截止时间
        """
        async with self._uow_factory() as uow:
            return await uow.llm_usage.cleanup_audit(before)
