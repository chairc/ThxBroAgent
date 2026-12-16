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

"""模型健康巡检服务单元测试。

覆盖启用官方模型的巡检范围、连续两次失败才置 unhealthy、
成功即恢复、手动巡检不存在模型的 404，以及 Redis 锁不可用时的降级。
"""
from datetime import datetime
from typing import Dict, List, Optional

import pytest

from app.application.app_config.catalog.model_health_service import ModelHealthService
from app.application.errors.exceptions import NotFoundError
from app.domain.app_config.models.llm_model import (
    LLMModel,
    ModelHealthStatus,
    ModelProbeResult,
    ModelProvider,
    ModelScope,
)


class _FakeModelRepo:
    """内存模型仓库"""

    def __init__(self, models: List[LLMModel]) -> None:
        self.models: Dict[str, LLMModel] = {model.id: model for model in models}
        self.health_writes: List[tuple] = []

    async def list_enabled_official(self) -> List[LLMModel]:
        return [
            model for model in self.models.values()
            if model.scope is ModelScope.OFFICIAL and model.enabled
        ]

    async def get(self, model_id: str) -> Optional[LLMModel]:
        return self.models.get(model_id)

    async def update_health(self, model_id, status, checked_at, error):
        self.health_writes.append((model_id, status, checked_at, error))
        self.models[model_id].health_status = status
        self.models[model_id].health_error = error


class _FakeUsageRepo:
    """内存用量仓库（仅关注审计清理调用）"""

    def __init__(self) -> None:
        self.cleanup_cutoffs: List[datetime] = []

    async def cleanup_audit(self, before: datetime) -> int:
        self.cleanup_cutoffs.append(before)
        return 0


class _FakeUow:
    """最小 UoW"""

    def __init__(self, models: List[LLMModel]) -> None:
        self.llm_model = _FakeModelRepo(models)
        self.llm_usage = _FakeUsageRepo()

    async def __aenter__(self) -> "_FakeUow":
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> bool:
        return False


class _FakeCatalog:
    """按序返回预设探活结果的目录服务替身"""

    def __init__(self, results: List[ModelProbeResult]) -> None:
        self._results = list(results)
        self.probed: List[str] = []

    async def probe(self, model: LLMModel) -> ModelProbeResult:
        self.probed.append(model.id)
        return self._results.pop(0)


def _official(**overrides) -> LLMModel:
    """构造官方模型"""
    payload = dict(
        display_name="官方主模型",
        scope=ModelScope.OFFICIAL,
        provider=ModelProvider.OPENAI,
        base_url="https://api.deepseek.com",
        model_name="deepseek-flash",
        api_key="sk-official-abcd",
    )
    payload.update(overrides)
    return LLMModel(**payload)


def _ok() -> ModelProbeResult:
    return ModelProbeResult(success=True, message="ok", latency_ms=12)


def _fail(message: str = "boom") -> ModelProbeResult:
    return ModelProbeResult(success=False, message=message)


def _service(uow: _FakeUow, catalog: _FakeCatalog) -> ModelHealthService:
    return ModelHealthService(uow_factory=lambda: uow, catalog_service=catalog)


@pytest.mark.asyncio
async def test_run_once_probes_enabled_official_and_cleans_audit():
    enabled = _official()
    disabled = _official(display_name="停用模型", enabled=False)
    personal = _official(
        display_name="个人模型", scope=ModelScope.PERSONAL, owner_user_id="u1",
    )
    uow = _FakeUow([enabled, disabled, personal])
    catalog = _FakeCatalog([_ok()])

    unhealthy = await _service(uow, catalog).run_once()

    assert unhealthy == 0
    assert catalog.probed == [enabled.id]
    assert enabled.health_status is ModelHealthStatus.HEALTHY
    assert uow.llm_usage.cleanup_cutoffs, "巡检应顺带清理过期审计"
    assert all(cutoff.tzinfo is None for cutoff in uow.llm_usage.cleanup_cutoffs)


@pytest.mark.asyncio
async def test_single_failure_keeps_previous_status():
    model = _official()
    uow = _FakeUow([model])
    catalog = _FakeCatalog([_fail("connection refused")])

    await _service(uow, catalog).run_once()

    assert model.health_status is ModelHealthStatus.UNKNOWN
    assert model.health_error == "connection refused"


@pytest.mark.asyncio
async def test_two_consecutive_failures_mark_unhealthy():
    model = _official()
    uow = _FakeUow([model])
    catalog = _FakeCatalog([_fail("first"), _fail("second")])
    service = _service(uow, catalog)

    await service.run_once()
    await service.run_once()

    assert model.health_status is ModelHealthStatus.UNHEALTHY
    assert model.health_error == "second"


@pytest.mark.asyncio
async def test_success_restores_healthy_and_resets_counter():
    model = _official()
    uow = _FakeUow([model])
    catalog = _FakeCatalog([_fail(), _ok(), _fail()])
    service = _service(uow, catalog)

    await service.run_once()
    await service.run_once()
    assert model.health_status is ModelHealthStatus.HEALTHY
    assert model.health_error is None

    # 成功一次后计数已清零，再失败一次不应直接置 unhealthy
    await service.run_once()
    assert model.health_status is ModelHealthStatus.HEALTHY


@pytest.mark.asyncio
async def test_manual_probe_unknown_model_raises_not_found():
    uow = _FakeUow([])
    catalog = _FakeCatalog([])

    with pytest.raises(NotFoundError):
        await _service(uow, catalog).probe_model("missing")


@pytest.mark.asyncio
async def test_manual_probe_writes_health_and_truncates_error():
    model = _official()
    uow = _FakeUow([model])
    catalog = _FakeCatalog([_fail("x" * 1024)])

    await _service(uow, catalog).probe_model(model.id)

    assert model.health_status is ModelHealthStatus.UNKNOWN
    assert len(model.health_error) == 512


@pytest.mark.asyncio
async def test_manual_probe_writes_naive_utc_timestamp():
    """health_checked_at 列为 TIMESTAMP WITHOUT TIME ZONE，写入值必须为 naive UTC"""
    model = _official()
    uow = _FakeUow([model])
    catalog = _FakeCatalog([_ok()])

    await _service(uow, catalog).probe_model(model.id)

    _, _, checked_at, _ = uow.llm_model.health_writes[0]
    assert checked_at.tzinfo is None


@pytest.mark.asyncio
async def test_probe_lock_degrades_when_redis_unavailable(monkeypatch):
    """Redis 不可用时放行本地巡检，避免巡检永久停摆"""
    from app.bootstrap.wiring import models as wiring_models

    def _broken_redis():
        raise RuntimeError("redis down")

    monkeypatch.setattr(wiring_models, "get_redis", _broken_redis)

    assert await wiring_models._try_acquire_probe_lock() is True


@pytest.mark.asyncio
async def test_probe_loop_start_is_idempotent(monkeypatch):
    """重复启动健康巡检只保留一个任务（多入口启停不叠加循环）"""
    from app.bootstrap.wiring import models as wiring_models

    monkeypatch.setattr(wiring_models, "_health_task", None)

    await wiring_models.start_model_health_probe()
    first = wiring_models._health_task
    await wiring_models.start_model_health_probe()

    assert first is not None
    assert wiring_models._health_task is first
    await wiring_models.stop_model_health_probe()
    assert wiring_models._health_task is None
