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

"""S1 Coordinator-Worker: 子预算切分策略。

设计边界:
- Worker与Coordinator共享同一用户请求的资源额度,若每个Worker都拿满默认预算,
  N个Worker即造成N倍资源放大;故从父会话「剩余额度」中按份额切分。
- 只切出剩余额度的一部分(默认60%),剩余留给Coordinator整合、重试与后续轮次,
  避免Worker耗尽全部额度导致父会话无法收尾。
- 每个Worker均分切出额度,向下取整;不足1的额度不切出(Worker该工具沿用默认预算,
  由WorkerDelegateTool的并发上限兜底)。
"""
from typing import Dict, Optional

# 默认分配给全部Worker的总份额(占父会话剩余额度比例)
DEFAULT_WORKER_BUDGET_SHARE_RATIO = 0.6


def normalize_share_ratio(ratio: Optional[float]) -> float:
    """把 Worker 预算份额收敛到合法区间

    Args:
        ratio: 预算份额；None 或非法值回落默认

    Returns:
        float: 合法份额，(0, 1]
    """
    if ratio is None:
        return DEFAULT_WORKER_BUDGET_SHARE_RATIO
    try:
        value = float(ratio)
    except (TypeError, ValueError):
        return DEFAULT_WORKER_BUDGET_SHARE_RATIO
    if value <= 0 or value > 1:
        return DEFAULT_WORKER_BUDGET_SHARE_RATIO
    return value


def split_worker_budgets(
        parent_remaining: Dict[str, int],
        worker_count: int,
        share_ratio: Optional[float] = None,
) -> Dict[str, int]:
    """从父会话剩余额度切分出「每个Worker」的子预算

    Args:
        parent_remaining: 父会话各工具剩余额度(tracker.get_remaining_budgets)
        worker_count: 本次并行Worker数量
        share_ratio: Worker总份额占剩余额度比例(默认0.6)

    Returns:
        {工具名: 每个Worker额度};总量不超过剩余额度×份额,不足1的项不返回
    """
    if worker_count <= 0 or not parent_remaining:
        return {}
    ratio = normalize_share_ratio(share_ratio)
    budgets: Dict[str, int] = {}
    for tool_name, available in parent_remaining.items():
        if not tool_name or not available or available <= 0:
            continue
        reserved_total = int(available * ratio)
        per_worker = reserved_total // worker_count
        if per_worker <= 0:
            continue
        budgets[tool_name] = per_worker
    return budgets
