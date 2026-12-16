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

"""模型目录与用量仓储端口。

抽象模型清单读写、默认互斥、健康状态回写与用量/审计存取；
密钥加解密由实现负责，业务层只处理明文。
"""
from datetime import date, datetime
from typing import Dict, List, Literal, Optional, Protocol, Sequence, Tuple

from app.domain.app_config.models.llm_model import (
    LLMModel,
    ModelCallAudit,
    ModelHealthStatus,
    ModelScope,
    ModelUsageRow,
    ModelUsageSnapshot,
)


class LLMModelRepository(Protocol):
    """模型清单仓库协议"""

    async def list_all(self) -> List[LLMModel]:
        """查询全部模型（官方在前，个人在后）"""
        ...

    async def list_by_scope(
            self, scope: ModelScope, owner_user_id: Optional[str] = None,
    ) -> List[LLMModel]:
        """按归属范围查询模型

        Args:
            scope: 归属范围
            owner_user_id: 个人模型所有者（None=全部个人模型）
        """
        ...

    async def list_enabled_official(self) -> List[LLMModel]:
        """查询全部启用的官方模型"""
        ...

    async def list_available_for_user(self, user_id: str) -> List[LLMModel]:
        """查询用户可用模型（启用的官方模型 + 本人启用的个人模型）

        Args:
            user_id: 用户 ID
        """
        ...

    async def get(self, model_id: str) -> Optional[LLMModel]:
        """按主键查询模型

        Args:
            model_id: 模型 ID
        """
        ...

    async def get_by_display_name(
            self, display_name: str, scope: ModelScope,
            owner_user_id: Optional[str] = None,
    ) -> Optional[LLMModel]:
        """按展示名称查询模型

        Args:
            display_name: 展示名称
            scope: 归属范围
            owner_user_id: 个人模型所有者
        """
        ...

    async def count_by_owner(self, owner_user_id: str) -> int:
        """统计用户个人模型数量

        Args:
            owner_user_id: 用户 ID
        """
        ...

    async def create(self, model: LLMModel) -> None:
        """新建模型（密钥加密落库）

        Args:
            model: 领域模型
        """
        ...

    async def update(self, model: LLMModel) -> None:
        """更新模型（密钥为空表示保持原值）

        Args:
            model: 领域模型
        """
        ...

    async def delete(self, model_id: str) -> None:
        """删除模型

        Args:
            model_id: 模型 ID
        """
        ...

    async def set_default(self, model_id: str) -> None:
        """设为同 scope/owner 内默认（自动清除其他默认）

        Args:
            model_id: 模型 ID
        """
        ...

    async def set_enabled(self, model_id: str, enabled: bool) -> None:
        """启停模型

        Args:
            model_id: 模型 ID
            enabled: 是否启用
        """
        ...

    async def update_health(
            self, model_id: str, status: ModelHealthStatus,
            checked_at: datetime, error: Optional[str],
    ) -> None:
        """回写健康巡检状态

        Args:
            model_id: 模型 ID
            status: 健康状态
            checked_at: 巡检时间
            error: 失败原因
        """
        ...


class LLMUsageRepository(Protocol):
    """模型用量与审计仓库协议"""

    async def get_snapshot(
            self, user_id: str, model_id: str, usage_date: date,
    ) -> ModelUsageSnapshot:
        """读取单用户单模型当日用量

        Args:
            user_id: 用户 ID
            model_id: 模型 ID
            usage_date: 用量日期
        """
        ...

    async def list_snapshots(
            self, user_id: str, usage_date: date, model_ids: Sequence[str],
    ) -> Dict[str, ModelUsageSnapshot]:
        """批量读取当日用量（键为模型 ID）

        Args:
            user_id: 用户 ID
            usage_date: 用量日期
            model_ids: 模型 ID 列表
        """
        ...

    async def add_usage(
            self, user_id: str, model_id: str, usage_date: date,
            request_count: int, prompt_tokens: int, completion_tokens: int,
    ) -> None:
        """原子累加当日用量

        Args:
            user_id: 用户 ID
            model_id: 模型 ID
            usage_date: 用量日期
            request_count: 请求次数增量
            prompt_tokens: 输入 token 增量
            completion_tokens: 输出 token 增量
        """
        ...

    async def aggregate(
            self, from_date: date, to_date: date,
            group_by: Literal["model", "user", "day"],
    ) -> List[ModelUsageRow]:
        """按模型/用户/天聚合用量

        Args:
            from_date: 起始日期（含）
            to_date: 结束日期（含）
            group_by: 分组维度
        """
        ...

    async def add_audit(self, entry: ModelCallAudit) -> None:
        """写入调用审计

        Args:
            entry: 审计条目
        """
        ...

    async def list_audit(
            self, from_dt: Optional[datetime], to_dt: Optional[datetime],
            model_id: Optional[str], user_id: Optional[str],
            offset: int, limit: int,
    ) -> Tuple[List[ModelCallAudit], int]:
        """分页查询调用审计

        Args:
            from_dt: 起始时间
            to_dt: 结束时间
            model_id: 模型 ID 过滤
            user_id: 用户 ID 过滤
            offset: 偏移量
            limit: 返回数量上限
        """
        ...

    async def cleanup_audit(self, before: datetime) -> int:
        """删除指定时间之前的审计

        Args:
            before: 截止时间
        """
        ...
