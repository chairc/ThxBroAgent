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

"""模型用量聚合与单轮累加器测试。

覆盖聚合参数透传、审计清理透传，以及累加器合并多次调用用量、
无用量成功不落库、失败无用量也写审计。
"""
from datetime import date, datetime
from typing import Any, List

import pytest

from app.application.app_config.usage.model_usage_service import ModelUsageService
from app.application.app_config.usage.turn_usage_accumulator import TurnUsageAccumulator
from app.domain.app_config.models.llm_model import (
    ModelCallStatus,
    ModelScope,
    ModelUsageRow,
)
from app.domain.ports.llm.usage import LLMUsageStats


class _FakeUsageRepo:
    """记录聚合/清理调用的仓库"""

    def __init__(self) -> None:
        self.aggregate_calls: List[tuple] = []
        self.cleaned: List[datetime] = []
        self.rows: List[ModelUsageRow] = []

    async def aggregate(self, from_date, to_date, group_by):
        self.aggregate_calls.append((from_date, to_date, group_by))
        return self.rows

    async def cleanup_audit(self, before):
        self.cleaned.append(before)
        return 7


class _FakeUow:
    """最小 UoW"""

    def __init__(self, repo: _FakeUsageRepo) -> None:
        self.llm_usage = repo

    async def __aenter__(self) -> "_FakeUow":
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> bool:
        return False


class _FakeService:
    """记录落库调用的用量服务替身"""

    def __init__(self) -> None:
        self.records: List[tuple] = []
        self.audits: List[Any] = []

    async def record(self, user_id, model_id, request_count, prompt_tokens, completion_tokens):
        self.records.append((user_id, model_id, request_count, prompt_tokens, completion_tokens))

    async def record_audit(self, entry):
        self.audits.append(entry)


class _ParsedModel:
    """解析结果替身"""

    model_id = "m1"
    model_name = "deepseek-flash"
    scope = ModelScope.OFFICIAL


@pytest.mark.asyncio
async def test_aggregate_passes_range_and_group_by():
    repo = _FakeUsageRepo()
    repo.rows = [ModelUsageRow(key="m1", label="官方主模型", request_count=2, prompt_tokens=10)]
    service = ModelUsageService(uow_factory=lambda: _FakeUow(repo))

    rows = await service.aggregate(date(2026, 12, 1), date(2026, 12, 9), "user")

    assert rows == repo.rows
    assert repo.aggregate_calls == [(date(2026, 12, 1), date(2026, 12, 9), "user")]


@pytest.mark.asyncio
async def test_cleanup_audit_passes_through():
    repo = _FakeUsageRepo()
    service = ModelUsageService(uow_factory=lambda: _FakeUow(repo))

    deleted = await service.cleanup_audit(datetime(2026, 11, 9))

    assert deleted == 7
    assert repo.cleaned == [datetime(2026, 11, 9)]


@pytest.mark.asyncio
async def test_accumulator_merges_calls_and_writes_audit():
    service = _FakeService()
    accumulator = TurnUsageAccumulator(service, "u1", _ParsedModel(), session_id="s1")

    accumulator.record(LLMUsageStats(prompt_tokens=10, completion_tokens=5))
    accumulator.record(LLMUsageStats(prompt_tokens=20, completion_tokens=7))
    await accumulator.flush(latency_ms=1234)

    assert service.records == [("u1", "m1", 2, 30, 12)]
    audit = service.audits[0]
    assert audit.model_id == "m1"
    assert audit.model_name == "deepseek-flash"
    assert audit.scope is ModelScope.OFFICIAL
    assert audit.session_id == "s1"
    assert audit.request_count == 2
    assert audit.prompt_tokens == 30
    assert audit.completion_tokens == 12
    assert audit.latency_ms == 1234
    assert audit.status is ModelCallStatus.OK


@pytest.mark.asyncio
async def test_accumulator_success_without_usage_writes_nothing():
    service = _FakeService()
    accumulator = TurnUsageAccumulator(service, "u1", _ParsedModel())

    await accumulator.flush()

    assert service.records == []
    assert service.audits == []


@pytest.mark.asyncio
async def test_accumulator_failure_without_usage_writes_error_audit():
    service = _FakeService()
    accumulator = TurnUsageAccumulator(service, "u1", _ParsedModel())

    await accumulator.flush(success=False, error_code="LLMError")

    assert service.records == []
    assert service.audits[0].status is ModelCallStatus.ERROR
    assert service.audits[0].error_code == "LLMError"


@pytest.mark.asyncio
async def test_accumulator_without_user_skips_flush():
    service = _FakeService()
    accumulator = TurnUsageAccumulator(service, None, _ParsedModel())

    accumulator.record(LLMUsageStats(prompt_tokens=1, completion_tokens=1))
    await accumulator.flush()

    assert service.records == []
    assert service.audits == []
