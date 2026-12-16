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

"""模型配额预检测试。

覆盖官方模型请求/token 双上限、额度为 0 视为不限、个人模型不限量，
以及配额拒绝的业务码 46002。
"""
from typing import List, Optional

import pytest

from app.application.app_config.usage.model_usage_service import ModelUsageService, usage_today
from app.application.errors.exceptions import ModelQuotaExceededError
from app.domain.app_config.models.llm_model import ModelScope, ModelUsageSnapshot


class _FakeUsageRepo:
    """记录调用的用量仓库"""

    def __init__(self, snapshot: Optional[ModelUsageSnapshot] = None) -> None:
        self.snapshot = snapshot or ModelUsageSnapshot()
        self.requests: List[tuple] = []

    async def get_snapshot(self, user_id, model_id, usage_date):
        self.requests.append(("get_snapshot", user_id, model_id, usage_date))
        return self.snapshot


class _FakeUow:
    """最小 UoW"""

    def __init__(self, repo: _FakeUsageRepo) -> None:
        self.llm_usage = repo

    async def __aenter__(self) -> "_FakeUow":
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> bool:
        return False


def _service(repo: _FakeUsageRepo) -> ModelUsageService:
    """构造用量服务"""
    return ModelUsageService(uow_factory=lambda: _FakeUow(repo))


@pytest.mark.asyncio
async def test_personal_model_skips_precheck():
    repo = _FakeUsageRepo(ModelUsageSnapshot(request_count=999, prompt_tokens=999999))
    service = _service(repo)

    await service.precheck("u1", "m1", "my-model", ModelScope.PERSONAL, 1, 1)

    assert repo.requests == []


@pytest.mark.asyncio
async def test_zero_limits_mean_unlimited():
    repo = _FakeUsageRepo(ModelUsageSnapshot(request_count=999, prompt_tokens=999999))
    service = _service(repo)

    await service.precheck("u1", "m1", "official", ModelScope.OFFICIAL, 0, 0)

    assert repo.requests == []


@pytest.mark.asyncio
async def test_daily_request_limit_reached_rejected():
    repo = _FakeUsageRepo(ModelUsageSnapshot(request_count=5, prompt_tokens=10))
    service = _service(repo)

    with pytest.raises(ModelQuotaExceededError) as exc:
        await service.precheck("u1", "m1", "official", ModelScope.OFFICIAL, 5, 0)

    assert exc.value.code == 46002
    assert exc.value.status_code == 429
    assert exc.value.model_id == "m1"
    assert exc.value.model_name == "official"


@pytest.mark.asyncio
async def test_daily_token_limit_reached_rejected():
    repo = _FakeUsageRepo(ModelUsageSnapshot(request_count=1, prompt_tokens=700, completion_tokens=400))
    service = _service(repo)

    with pytest.raises(ModelQuotaExceededError) as exc:
        await service.precheck("u1", "m1", "official", ModelScope.OFFICIAL, 0, 1000)

    assert exc.value.code == 46002


@pytest.mark.asyncio
async def test_under_limits_passes_and_counts_today():
    repo = _FakeUsageRepo(ModelUsageSnapshot(request_count=4, prompt_tokens=500, completion_tokens=400))
    service = _service(repo)

    await service.precheck("u1", "m1", "official", ModelScope.OFFICIAL, 5, 1000)

    assert repo.requests[0][0] == "get_snapshot"
    assert repo.requests[0][3] == usage_today()
