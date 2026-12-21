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

"""积分定价与换算（纯函数）。

支持全局默认换算率、模型倍率、功能倍率与缓存 token 权重；
缓存权重支持模型级覆盖，未配置时回退全局配置；
未配置时退化为「ceil((prompt + completion) / token_rate)」。
"""
import math
from typing import Any, Dict, Optional

from app.domain.subscription.models.credit import ceil_credit

DEFAULT_TOKEN_RATE = 1000

DEFAULT_CREDIT_PRICING: Dict[str, Any] = {
    "default_token_rate": DEFAULT_TOKEN_RATE,
    "model_multipliers": {},
    "feature_multipliers": {},
    "cached_token_weight": 1.0,
}


def normalize_pricing(raw: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """把原始配置补齐为完整定价配置（缺失字段回落默认值）

    Args:
        raw: 原始配置字典（可为 None）

    Returns:
        规范化后的定价配置副本
    """
    pricing: Dict[str, Any] = {
        "default_token_rate": DEFAULT_TOKEN_RATE,
        "model_multipliers": {},
        "feature_multipliers": {},
        "cached_token_weight": 1.0,
    }
    if not isinstance(raw, dict):
        return pricing
    rate = raw.get("default_token_rate")
    if isinstance(rate, (int, float)) and not isinstance(rate, bool) and rate >= 1:
        pricing["default_token_rate"] = int(rate)
    for field in ("model_multipliers", "feature_multipliers"):
        value = raw.get(field)
        if isinstance(value, dict):
            pricing[field] = {
                str(key): float(mult)
                for key, mult in value.items()
                if isinstance(mult, (int, float)) and not isinstance(mult, bool) and mult > 0
            }
    weight = raw.get("cached_token_weight")
    if isinstance(weight, (int, float)) and not isinstance(weight, bool) and 0 <= weight <= 1:
        pricing["cached_token_weight"] = float(weight)
    return pricing


def resolve_cached_token_weight(
        model_weight: Optional[float],
        pricing: Optional[Dict[str, Any]] = None,
) -> float:
    """解析生效的缓存 token 权重（模型级合法值优先，否则回退全局配置）

    Args:
        model_weight: 模型级权重（None 或非法值表示未配置）
        pricing: 全局定价配置（None 使用默认）

    Returns:
        生效权重（0~1，全局缺省为 1.0）
    """
    if (
        isinstance(model_weight, (int, float))
        and not isinstance(model_weight, bool)
        and math.isfinite(model_weight)
        and 0 <= model_weight <= 1
    ):
        return float(model_weight)
    return float(normalize_pricing(pricing)["cached_token_weight"])


def compute_credit_cost(
        *,
        prompt_tokens: int,
        completion_tokens: int,
        cached_tokens: int = 0,
        model_id: str = "",
        feature: str = "chat",
        plan_rate: Optional[int] = None,
        pricing: Optional[Dict[str, Any]] = None,
        cached_token_weight: Optional[float] = None,
) -> float:
    """计算一次调用的应扣积分

    Args:
        prompt_tokens: 输入 token 数
        completion_tokens: 输出 token 数
        cached_tokens: 命中缓存的输入 token 数
        model_id: 模型标识（用于模型倍率查找）
        feature: 功能场景标识（chat/agent/search/image 等）
        plan_rate: 被扣减段所属计划的 token_rate（优先于全局默认）
        pricing: 定价配置（None 使用默认）
        cached_token_weight: 模型级缓存 token 权重（None 回退全局配置）

    Returns:
        应扣积分（token 为 0 时返回 0.0，正数向上取整到 2 位小数且最小 0.01）
    """
    prompt = max(0, int(prompt_tokens or 0))
    completion = max(0, int(completion_tokens or 0))
    cached = max(0, min(int(cached_tokens or 0), prompt))
    if prompt + completion <= 0:
        return 0.0
    config = normalize_pricing(pricing)
    effective_rate = int(plan_rate or 0)
    if effective_rate <= 0:
        effective_rate = int(config["default_token_rate"])
    cache_ratio = (cached / prompt) if prompt > 0 else 0.0
    weight = resolve_cached_token_weight(cached_token_weight, config)
    billable = prompt * (1 - cache_ratio * (1 - weight)) + completion
    model_mult = config["model_multipliers"].get(
        model_id, config["model_multipliers"].get("*", 1.0),
    )
    feature_mult = config["feature_multipliers"].get(feature, 1.0)
    return ceil_credit(billable * float(model_mult) * float(feature_mult) / effective_rate)


def validate_pricing(raw: Any) -> Dict[str, Any]:
    """校验并规范化管理端提交的定价配置

    Args:
        raw: 提交的定价配置字典

    Raises:
        ValueError: 配置字段缺失或取值非法

    Returns:
        规范化后的定价配置
    """
    if not isinstance(raw, dict):
        raise ValueError("pricing must be an object")
    rate = raw.get("default_token_rate")
    if not isinstance(rate, int) or isinstance(rate, bool) or rate < 1:
        raise ValueError("default_token_rate must be an integer >= 1")
    weight = raw.get("cached_token_weight", 1.0)
    if (
        not isinstance(weight, (int, float)) or isinstance(weight, bool)
        or weight < 0 or weight > 1
    ):
        raise ValueError("cached_token_weight must be within [0, 1]")
    result: Dict[str, Any] = {
        "default_token_rate": rate,
        "model_multipliers": {},
        "feature_multipliers": {},
        "cached_token_weight": float(weight),
    }
    for field in ("model_multipliers", "feature_multipliers"):
        mapping = raw.get(field)
        if mapping is None:
            mapping = {}
        if not isinstance(mapping, dict):
            raise ValueError(f"{field} must be an object")
        for key, value in mapping.items():
            if not str(key).strip():
                raise ValueError(f"{field} keys must not be empty")
            if (
                not isinstance(value, (int, float)) or isinstance(value, bool)
                or value <= 0
            ):
                raise ValueError(f"{field} multipliers must be positive numbers")
            result[field][str(key)] = float(value)
    return result
