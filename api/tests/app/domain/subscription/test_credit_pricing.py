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

"""积分定价与换算测试。"""
import pytest

from app.domain.subscription.services.credit_pricing import (
    DEFAULT_CREDIT_PRICING,
    compute_credit_cost,
    normalize_pricing,
    resolve_cached_token_weight,
    validate_pricing,
)


def test_default_pricing_matches_basic_conversion():
    """默认配置退化为向上取整到两位小数的 (prompt+completion)/rate"""
    cost = compute_credit_cost(
        prompt_tokens=10000, completion_tokens=2400,
        pricing=DEFAULT_CREDIT_PRICING,
    )
    assert cost == 12.4


def test_plan_rate_overrides_default():
    """计划 token_rate 优先于全局默认值"""
    cost = compute_credit_cost(
        prompt_tokens=1200, completion_tokens=0,
        plan_rate=100, pricing=DEFAULT_CREDIT_PRICING,
    )
    assert cost == 12


def test_model_and_feature_multipliers():
    """模型倍率与功能倍率生效"""
    pricing = normalize_pricing({
        "default_token_rate": 1000,
        "model_multipliers": {"m1": 2.0, "*": 1.0},
        "feature_multipliers": {"search": 1.5},
    })
    cost = compute_credit_cost(
        prompt_tokens=1000, completion_tokens=0,
        model_id="m1", feature="search", pricing=pricing,
    )
    assert cost == 3  # 1000 * 2 * 1.5 / 1000 = 3


def test_cached_token_weight_applies():
    """缓存权重生效（默认 1.0 不折扣）"""
    discounted = normalize_pricing({"cached_token_weight": 0.2})
    cost = compute_credit_cost(
        prompt_tokens=1000, completion_tokens=0, cached_tokens=500,
        pricing=discounted,
    )
    # 1000 * (1 - 0.5 * 0.8) = 600 → 0.6 积分
    assert cost == 0.6
    default_cost = compute_credit_cost(
        prompt_tokens=1000, completion_tokens=0, cached_tokens=500,
        pricing=DEFAULT_CREDIT_PRICING,
    )
    assert default_cost == 1


def test_resolve_cached_token_weight_priority():
    """模型级合法权重优先，缺省或非法值回退全局配置"""
    pricing = normalize_pricing({"cached_token_weight": 0.4})
    assert resolve_cached_token_weight(0.25, pricing) == 0.25
    assert resolve_cached_token_weight(0, pricing) == 0.0
    assert resolve_cached_token_weight(1, pricing) == 1.0
    assert resolve_cached_token_weight(None, pricing) == 0.4
    assert resolve_cached_token_weight(1.5, pricing) == 0.4
    assert resolve_cached_token_weight(-0.1, pricing) == 0.4
    assert resolve_cached_token_weight(True, pricing) == 0.4
    assert resolve_cached_token_weight(None, DEFAULT_CREDIT_PRICING) == 1.0


def test_model_cached_token_weight_overrides_pricing():
    """compute_credit_cost 使用模型级缓存权重覆盖全局权重"""
    cost = compute_credit_cost(
        prompt_tokens=1000, completion_tokens=0, cached_tokens=500,
        pricing=normalize_pricing({"cached_token_weight": 1.0}),
        cached_token_weight=0.2,
    )
    assert cost == 0.6  # (500 + 500 * 0.2) / 1000


def test_zero_tokens_returns_zero():
    """无 token 不扣积分"""
    assert compute_credit_cost(prompt_tokens=0, completion_tokens=0) == 0


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        ({"default_token_rate": 0}, "default_token_rate"),
        ({"default_token_rate": 1000, "cached_token_weight": 2}, "cached_token_weight"),
        ({"default_token_rate": 1000, "model_multipliers": {"m": -1}}, "multipliers"),
        ({"default_token_rate": 1000, "feature_multipliers": []}, "feature_multipliers"),
    ],
)
def test_validate_pricing_rejects_invalid(raw, message):
    """非法定价配置被拒绝"""
    with pytest.raises(ValueError) as exc:
        validate_pricing(raw)
    assert message in str(exc.value)
