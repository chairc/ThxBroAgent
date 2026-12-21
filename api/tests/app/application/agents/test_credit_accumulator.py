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

"""积分用量累加器测试：结算参数透传与模型级缓存权重装配。"""
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.application.agents.task.credit_accumulator import CreditUsageAccumulator
from app.application.agents.task.factory import TaskFactoryMixin


@pytest.mark.asyncio
async def test_accumulator_flushes_cached_token_weight() -> None:
    """flush 将模型级缓存权重、倍率与聚合 token 一并传给结算服务"""
    service = AsyncMock()
    accumulator = CreditUsageAccumulator(
        service, "u1", "s1",
        model_id="m1", feature="chat",
        model_multiplier=1.5, cached_token_weight=0.25,
    )
    accumulator.record(SimpleNamespace(
        prompt_tokens=100, cached_tokens=40, completion_tokens=20,
    ))
    accumulator.record(SimpleNamespace(
        prompt_tokens=50, cached_tokens=10, completion_tokens=10,
    ))

    await accumulator.flush()

    service.consume.assert_awaited_once()
    kwargs = service.consume.await_args.kwargs
    assert kwargs["prompt_tokens"] == 150
    assert kwargs["cached_tokens"] == 50
    assert kwargs["completion_tokens"] == 30
    assert kwargs["model_id"] == "m1"
    assert kwargs["model_multiplier"] == 1.5
    assert kwargs["cached_token_weight"] == 0.25
    assert kwargs["request_count"] == 2


@pytest.mark.asyncio
async def test_factory_passes_model_cached_token_weight(monkeypatch) -> None:
    """任务工厂从本轮模型解析结果取出缓存权重并装配到累加器"""
    monkeypatch.setenv("CREDITS_ENABLED", "on")
    service = AsyncMock()
    factory = TaskFactoryMixin()
    factory._credit_service = service
    session = SimpleNamespace(user_id="u1", id="s1")
    turn_model = SimpleNamespace(
        model_id="m1", credit_multiplier=1.0, cached_token_weight=0.4,
    )

    accumulator = factory._build_credit_accumulator(session, turn_model, "chat")
    assert accumulator is not None
    accumulator.record(SimpleNamespace(
        prompt_tokens=100, cached_tokens=50, completion_tokens=0,
    ))
    await accumulator.flush()

    kwargs = service.consume.await_args.kwargs
    assert kwargs["cached_token_weight"] == 0.4
    assert kwargs["model_id"] == "m1"
