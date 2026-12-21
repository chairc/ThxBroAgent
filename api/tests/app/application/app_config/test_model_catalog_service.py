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

"""模型目录服务单元测试。

覆盖官方/个人模型 CRUD、默认互斥、个人归属越权、数量上限、
参数白名单、聊天目录默认选择与探活失败路径。
"""
from datetime import date
from types import SimpleNamespace
from typing import Dict, List, Optional

import pytest

from app.application.app_config.catalog import model_catalog_service as catalog_module
from app.application.app_config.catalog.model_catalog_service import ModelCatalogService
from app.application.errors.exceptions import BadRequestError, ForbiddenError, NotFoundError
from app.domain.app_config.models.llm_model import (
    LLMModel,
    ModelProvider,
    ModelScope,
    ModelUsageSnapshot,
)
from app.interfaces.schemas.admin.llm_model import AdminLLMModelItem
from app.interfaces.schemas.app_config.llm_model import ChatModelItem


class _FakeModelRepo:
    """内存模型仓库"""

    def __init__(self) -> None:
        self.models: Dict[str, LLMModel] = {}

    async def list_all(self) -> List[LLMModel]:
        return list(self.models.values())

    async def list_by_scope(self, scope, owner_user_id=None) -> List[LLMModel]:
        return [
            model for model in self.models.values()
            if model.scope is scope
            and (scope is not ModelScope.PERSONAL
                 or owner_user_id is None
                 or model.owner_user_id == owner_user_id)
        ]

    async def list_enabled_official(self) -> List[LLMModel]:
        return [
            model for model in self.models.values()
            if model.scope is ModelScope.OFFICIAL and model.enabled
        ]

    async def list_available_for_user(self, user_id: str) -> List[LLMModel]:
        official = await self.list_enabled_official()
        personal = [
            model for model in self.models.values()
            if model.scope is ModelScope.PERSONAL
            and model.owner_user_id == user_id
            and model.enabled
        ]
        return official + personal

    async def get(self, model_id: str) -> Optional[LLMModel]:
        return self.models.get(model_id)

    async def get_by_display_name(self, display_name, scope, owner_user_id=None):
        for model in self.models.values():
            if model.display_name != display_name or model.scope is not scope:
                continue
            if scope is ModelScope.PERSONAL and model.owner_user_id != owner_user_id:
                continue
            return model
        return None

    async def count_by_owner(self, owner_user_id: str) -> int:
        return len([
            model for model in self.models.values()
            if model.scope is ModelScope.PERSONAL and model.owner_user_id == owner_user_id
        ])

    async def create(self, model: LLMModel) -> None:
        self.models[model.id] = model

    async def update(self, model: LLMModel) -> None:
        existing = self.models[model.id]
        if not model.api_key:
            model.api_key = existing.api_key
        self.models[model.id] = model

    async def delete(self, model_id: str) -> None:
        self.models.pop(model_id, None)

    async def set_default(self, model_id: str) -> None:
        target = self.models[model_id]
        for model in self.models.values():
            if model.scope is target.scope and model.owner_user_id == target.owner_user_id:
                model.is_default = False
        target.is_default = True

    async def set_enabled(self, model_id: str, enabled: bool) -> None:
        self.models[model_id].enabled = enabled

    async def update_health(self, model_id, status, checked_at, error):
        self.models[model_id].health_status = status
        self.models[model_id].health_error = error


class _FakeUsageRepo:
    """内存用量仓库"""

    def __init__(self) -> None:
        self.snapshots: Dict[str, ModelUsageSnapshot] = {}
        self.calls: List[tuple] = []

    async def list_snapshots(self, user_id, usage_date, model_ids):
        self.calls.append((user_id, usage_date, list(model_ids)))
        return {mid: self.snapshots[mid] for mid in model_ids if mid in self.snapshots}

    async def get_snapshot(self, user_id, model_id, usage_date):
        return self.snapshots.get(model_id, ModelUsageSnapshot())


class _FakeUserRepo:
    """内存用户仓库"""

    def __init__(self) -> None:
        self.users = {
            "u1": SimpleNamespace(id="u1", username="alice", email="alice@example.com"),
            "u2": SimpleNamespace(id="u2", username="bob", email="bob@example.com"),
        }

    async def get_by_id(self, user_id):
        return self.users.get(user_id)


class _FakeUow:
    """最小 UoW"""

    def __init__(self) -> None:
        self.llm_model = _FakeModelRepo()
        self.llm_usage = _FakeUsageRepo()
        self.user = _FakeUserRepo()

    async def __aenter__(self) -> "_FakeUow":
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> bool:
        return False


def _service(uow: _FakeUow, limit: int = 20) -> ModelCatalogService:
    """构造放行私网地址的服务实例"""
    return ModelCatalogService(
        uow_factory=lambda: uow,
        allow_private_base_url=True,
        personal_model_limit=limit,
    )


def _official(**overrides) -> LLMModel:
    """构造官方模型入参"""
    payload = dict(
        display_name="官方主模型",
        provider=ModelProvider.OPENAI,
        base_url="https://api.deepseek.com",
        model_name="deepseek-flash",
        api_key="sk-official-abcd",
    )
    payload.update(overrides)
    return LLMModel(**payload)


def _personal(**overrides) -> LLMModel:
    """构造个人模型入参"""
    payload = dict(
        display_name="我的模型",
        provider=ModelProvider.ANTHROPIC,
        base_url="https://api.anthropic.com",
        model_name="claude-sonnet-4",
        api_key="sk-personal-1234",
    )
    payload.update(overrides)
    return LLMModel(**payload)


@pytest.mark.asyncio
async def test_first_official_model_becomes_default():
    uow = _FakeUow()
    service = _service(uow)

    created = await service.create_official(_official())

    assert created.scope is ModelScope.OFFICIAL
    assert created.owner_user_id is None
    assert created.is_default is True


@pytest.mark.asyncio
async def test_duplicate_official_name_rejected():
    uow = _FakeUow()
    service = _service(uow)
    await service.create_official(_official())

    with pytest.raises(BadRequestError):
        await service.create_official(_official(base_url="https://api.other.com"))


@pytest.mark.asyncio
async def test_default_is_exclusive_inside_scope():
    uow = _FakeUow()
    service = _service(uow)
    first = await service.create_official(_official())
    second = await service.create_official(_official(
        display_name="官方备选", model_name="deepseek-v4-pro",
    ))
    assert second.is_default is False

    await service.set_default(second.id)

    assert uow.llm_model.models[first.id].is_default is False
    assert uow.llm_model.models[second.id].is_default is True


@pytest.mark.asyncio
async def test_personal_model_forces_owner_and_zero_quota():
    uow = _FakeUow()
    service = _service(uow)

    created = await service.create_personal(
        "u1",
        _personal(daily_request_limit=100, daily_token_limit=1000, is_default=True),
    )

    assert created.scope is ModelScope.PERSONAL
    assert created.owner_user_id == "u1"
    assert created.daily_request_limit == 0
    assert created.daily_token_limit == 0
    assert created.is_default is True


@pytest.mark.asyncio
async def test_personal_update_and_delete_enforce_ownership():
    uow = _FakeUow()
    service = _service(uow)
    created = await service.create_personal("u1", _personal())

    with pytest.raises(ForbiddenError):
        await service.update_personal("u2", created.id, _personal(display_name="改名"))
    with pytest.raises(ForbiddenError):
        await service.delete_personal("u2", created.id)
    with pytest.raises(ForbiddenError):
        await service.set_personal_default("u2", created.id)

    updated = await service.update_personal("u1", created.id, _personal(display_name="改名"))
    assert updated.display_name == "改名"


@pytest.mark.asyncio
async def test_personal_model_limit_enforced():
    uow = _FakeUow()
    service = _service(uow, limit=2)
    await service.create_personal("u1", _personal(display_name="模型一"))
    await service.create_personal("u1", _personal(display_name="模型二"))

    with pytest.raises(BadRequestError):
        await service.create_personal("u1", _personal(display_name="模型三"))


@pytest.mark.asyncio
async def test_credit_multiplier_param_validated():
    """模型 params 接受非负积分消耗倍率（0=免费），拒绝负数"""
    uow = _FakeUow()
    service = _service(uow)
    saved = await service.create_official(_official(params={"credit_multiplier": 2.5}))
    assert saved.params["credit_multiplier"] == 2.5
    free = await service.create_official(_official(
        display_name="免费模型", params={"credit_multiplier": 0},
    ))
    assert free.params["credit_multiplier"] == 0
    assert free.credit_multiplier == 0
    assert free.is_free_model is True
    with pytest.raises(BadRequestError):
        await service.create_personal(
            "u1", _personal(display_name="bad-multiplier", params={"credit_multiplier": -1}),
        )


@pytest.mark.asyncio
async def test_cached_token_weight_param_validated():
    """模型 params 接受 0~1 的缓存 token 权重，拒绝越界与非数字"""
    uow = _FakeUow()
    service = _service(uow)
    saved = await service.create_official(_official(
        params={"cached_token_weight": 0.25},
    ))
    assert saved.params["cached_token_weight"] == 0.25
    assert saved.cached_token_weight == 0.25
    zero = await service.create_official(_official(
        display_name="零权重模型", model_name="deepseek-flash-zero",
        params={"cached_token_weight": 0},
    ))
    assert zero.cached_token_weight == 0
    full = await service.create_official(_official(
        display_name="全价模型", model_name="deepseek-flash-full",
        params={"cached_token_weight": 1},
    ))
    assert full.cached_token_weight == 1
    assert _official().cached_token_weight is None
    for bad in (-0.1, 1.5, "abc"):
        with pytest.raises(BadRequestError):
            await service.create_personal(
                "u1",
                _personal(
                    display_name=f"bad-weight-{bad}",
                    params={"cached_token_weight": bad},
                ),
            )


@pytest.mark.asyncio
async def test_unknown_params_rejected():
    uow = _FakeUow()
    service = _service(uow)

    with pytest.raises(BadRequestError):
        await service.create_personal("u1", _personal(params={"unknown_key": 1}))


@pytest.mark.asyncio
async def test_private_base_url_rejected_when_guard_enabled():
    uow = _FakeUow()
    service = ModelCatalogService(lambda: uow, allow_private_base_url=False)

    with pytest.raises(BadRequestError):
        await service.create_personal("u1", _personal(base_url="http://127.0.0.1:11434"))


@pytest.mark.asyncio
async def test_missing_model_raises_not_found():
    uow = _FakeUow()
    service = _service(uow)

    with pytest.raises(NotFoundError):
        await service.update_personal("u1", "missing", _personal())
    with pytest.raises(NotFoundError):
        await service.delete_model("missing")


@pytest.mark.asyncio
async def test_chat_catalog_prefers_personal_then_official_default():
    uow = _FakeUow()
    service = _service(uow)
    official = await service.create_official(_official())
    personal = await service.create_personal("u1", _personal())
    uow.llm_usage.snapshots[official.id] = ModelUsageSnapshot(
        request_count=3, prompt_tokens=100, completion_tokens=50,
    )

    catalog = await service.list_available_chat_models("u1")

    assert [entry.model.id for entry in catalog.official] == [official.id]
    assert [entry.model.id for entry in catalog.personal] == [personal.id]
    assert catalog.default_model_id == personal.id
    assert catalog.official[0].quota.total_tokens == 150
    assert uow.llm_usage.calls[0][1] == date.today()


@pytest.mark.asyncio
async def test_chat_catalog_falls_back_to_first_official():
    uow = _FakeUow()
    service = _service(uow)
    official = await service.create_official(_official())
    uow.llm_model.models[official.id].is_default = False

    catalog = await service.list_available_chat_models("u1")

    assert catalog.default_model_id == official.id


@pytest.mark.asyncio
async def test_probe_requires_api_key():
    uow = _FakeUow()
    service = _service(uow)

    result = await service.probe(_personal(api_key=""))

    assert result.success is False
    assert "API key" in result.message


@pytest.mark.asyncio
async def test_probe_success_with_stub_llm(monkeypatch):
    class _StubLLM:
        async def invoke(self, messages):
            return {"content": "pong"}

    monkeypatch.setattr(catalog_module, "create_llm", lambda config: _StubLLM())
    uow = _FakeUow()
    service = _service(uow)

    result = await service.probe(_personal())

    assert result.success is True
    assert result.latency_ms >= 0


@pytest.mark.asyncio
async def test_probe_failure_returns_message(monkeypatch):
    class _BrokenLLM:
        async def invoke(self, messages):
            raise RuntimeError("401 unauthorized")

    monkeypatch.setattr(catalog_module, "create_llm", lambda config: _BrokenLLM())
    uow = _FakeUow()
    service = _service(uow)

    result = await service.probe(_personal())

    assert result.success is False
    assert "401" in result.message


@pytest.mark.asyncio
async def test_probe_with_saved_key_reuses_stored_key(monkeypatch):
    """编辑已有模型时密钥留空，探活应复用库中密钥"""
    captured: Dict[str, str] = {}

    class _StubLLM:
        async def invoke(self, messages):
            return {"content": "pong"}

    def _create(config):
        captured["api_key"] = config.api_key
        return _StubLLM()

    monkeypatch.setattr(catalog_module, "create_llm", _create)
    uow = _FakeUow()
    service = _service(uow)
    stored = await service.create_personal("u1", _personal())

    result = await service.probe_with_saved_key(_personal(api_key=""), stored.id, "u1")

    assert result.success is True
    assert captured["api_key"] == "sk-personal-1234"


@pytest.mark.asyncio
async def test_probe_with_saved_key_rejects_other_owner():
    uow = _FakeUow()
    service = _service(uow)
    stored = await service.create_personal("u1", _personal())

    with pytest.raises(ForbiddenError):
        await service.probe_with_saved_key(_personal(api_key=""), stored.id, "u2")


@pytest.mark.asyncio
async def test_probe_with_saved_key_unknown_model_raises_not_found():
    uow = _FakeUow()
    service = _service(uow)

    with pytest.raises(NotFoundError):
        await service.probe_with_saved_key(_personal(api_key=""), "missing", "u1")


@pytest.mark.asyncio
async def test_admin_list_contains_owner_and_never_leaks_key():
    uow = _FakeUow()
    service = _service(uow)
    await service.create_official(_official())
    await service.create_personal("u1", _personal())

    entries = await service.list_models("all")
    personal_entry = next(e for e in entries if e.model.scope is ModelScope.PERSONAL)

    assert personal_entry.owner_username == "alice"
    assert personal_entry.owner_email == "alice@example.com"

    dumped = AdminLLMModelItem.from_entry(personal_entry).model_dump()
    assert "api_key" not in dumped
    assert dumped["api_key_hint"] is None  # 内存仓库不生成提示串，但字段存在


@pytest.mark.asyncio
async def test_chat_item_exposes_only_capability_and_quota():
    uow = _FakeUow()
    service = _service(uow)
    official = await service.create_official(_official(
        supports_vision="auto", supports_tools=False,
        params={"credit_multiplier": 0},
    ))
    catalog = await service.list_available_chat_models("u1")

    item = ChatModelItem.from_entry(catalog.official[0]).model_dump()

    assert item["id"] == official.id
    assert item["supports_vision"] is True  # deepseek-flash 命中视觉注册表
    assert item["supports_tools"] is False
    assert item["quota"]["used_requests"] == 0
    assert item["credit_multiplier"] == 0
    assert "api_key" not in item


@pytest.mark.asyncio
async def test_classification_model_forces_fast_params_and_hides_from_chat_lists():
    uow = _FakeUow()
    service = _service(uow)
    await service.create_official(_official())

    saved = await service.save_classification_model(_official(
        display_name="分类模型",
        max_output_tokens=4096,
        params={"temperature": 0.3},
    ))

    assert saved.resolved_role == "fast"
    assert saved.is_default is False
    assert saved.supports_thinking is True
    assert saved.params["thinking_mode"] == "disabled"
    assert saved.params["reasoning_effort"] == "low"
    assert saved.params["temperature"] == 0.3

    official = await service.list_models("official")
    everything = await service.list_models("all")
    chat_catalog = await service.list_available_chat_models("u1")

    assert all(not entry.model.resolved_role for entry in official)
    assert all(not entry.model.resolved_role for entry in everything)
    assert all(not entry.model.resolved_role for entry in chat_catalog.official)


@pytest.mark.asyncio
async def test_classification_model_is_singleton_and_can_be_reset():
    uow = _FakeUow()
    service = _service(uow)

    first = await service.save_classification_model(_official(display_name="分类模型"))
    second = await service.save_classification_model(_official(
        display_name="分类模型", model_name="deepseek-v4-pro",
    ))

    assert second.id == first.id
    assert second.model_name == "deepseek-v4-pro"
    assert len([m for m in uow.llm_model.models.values() if m.resolved_role == "fast"]) == 1

    assert await service.delete_classification_model() is True
    assert await service.get_classification_model() is None
    assert await service.delete_classification_model() is False


@pytest.mark.asyncio
async def test_classification_model_does_not_become_default_and_cannot_be_default():
    uow = _FakeUow()
    service = _service(uow)

    first = await service.save_classification_model(_official(display_name="分类模型"))
    assert first.is_default is False

    chat = await service.create_official(_official())
    assert chat.is_default is True

    with pytest.raises(BadRequestError):
        await service.set_default(first.id)


@pytest.mark.asyncio
async def test_create_official_rejects_role_payload():
    uow = _FakeUow()
    service = _service(uow)

    with pytest.raises(BadRequestError):
        await service.create_official(_official(params={"derived_role": "fast"}))
