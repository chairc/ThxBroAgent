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

"""积分换算测试：向上取整、缺省费率、分段不同费率与零 token。"""
from app.domain.subscription.services.credit_chain import compute_credits


def test_ceil_rounding():
    """token 换算积分向上取整到两位小数"""
    assert compute_credits(1, 1000) == 0.01
    assert compute_credits(1000, 1000) == 1
    assert compute_credits(1001, 1000) == 1.01
    assert compute_credits(12400, 1000) == 12.4


def test_default_rate_when_missing_or_invalid():
    """缺省或非法费率回退 1000"""
    assert compute_credits(2000, None) == 2
    assert compute_credits(2000, 0) == 2
    assert compute_credits(2000, -5) == 2


def test_cross_segment_different_rates():
    """跨段按各自费率分别计价：100 tokens@10 + 50 tokens@20 = 12.5"""
    first = compute_credits(100, 10)
    second = compute_credits(50, 20)
    assert first == 10
    assert second == 2.5
    assert first + second == 12.5


def test_zero_tokens_not_charged():
    """零或负 token 不扣积分"""
    assert compute_credits(0, 1000) == 0
    assert compute_credits(-100, 1000) == 0
