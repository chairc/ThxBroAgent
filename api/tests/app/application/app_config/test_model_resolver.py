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

"""消息级模型解析器单元测试。

覆盖官方/个人模型归属校验、停用回退、实例与元数据缓存、TTL 过期重载
以及构建失败降级。
"""
import time
from typing import Any, Dict, List, Optional

import pytest

from app.application.app_config.catalog import model_resolver as resolver_module
from app.application.app_config.catalog.model_resolver import TurnModelResolver
from app.application.errors.exceptions import (
    ModelNotAccessibleError,
    ModelNotConfiguredError,
)
from app.domain.app_config.models.llm_model import LLMModel, ModelProvider, ModelScope


class _FakeModelRepo:
    """内存模型仓库"""

    def __init__(self, models: List[LLMModel]) -> None:
        self.models = {model.id: model for model in models}
        self.get_calls = 0

    async def get(self, model_id: str) -> Optional[LLMModel]:
        self.get_calls += 1
        return self.models.get(model_id)

    async def list_by_scope(self, scope, owner_user_id=None):
        return [
            model for model in self.models.values()
            if model.scope is scope
            and (scope is not ModelScope.PERSONAL
                 or owner_user_id is None
                 or model.owner_user_id == owner_user_id)
        ]

    async def list_enabled_official(self):
        return [
            model for model in self.models.values()
            if model.scope is ModelScope.OFFICIAL and model.enabled
        ]


class _FakeUow:
    """最小 UoW"""

    def __init__(self, repo: _FakeModelRepo) -> None:
        self.llm_model = repo

    async def __aenter__(self) -> "_FakeUow":
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> bool:
        return False


class _StubLLM:
    """LLM 替身"""

    def __init__(self, supports_images: bool) -> None:
        self.supports_images = supports_images


def _model(**overrides: Any) -> LLMModel:
    """构造模型领域对象"""
    payload = dict(
        id="m1",
        scope=ModelScope.PERSONAL,
        owner_user_id="u1",
        display_name="我的模型",
        provider=ModelProvider.OPENAI,
        base_url="https://api.deepseek.com",
        model_name="deepseek-flash",
        api_key="sk-test",
        context_window=128000,
        supports_vision="auto",
        daily_request_limit=0,
        daily_token_limit=0,
    )
    payload.update(overrides)
    return LLMModel(**payload)


def _resolver(repo: _FakeModelRepo) -> TurnModelResolver:
    """构造解析器"""
    return TurnModelResolver(uow_factory=lambda: _FakeUow(repo))


@pytest.mark.asyncio
async def test_resolve_personal_model_builds_llm_and_caches(monkeypatch):
    built: List[str] = []

    def _fake_create_llm(config):
        built.append(config.model_name)
        return _StubLLM(supports_images=True)

    monkeypatch.setattr(resolver_module, "create_llm", _fake_create_llm)
    repo = _FakeModelRepo([_model()])
    resolver = _resolver(repo)

    first = await resolver.resolve("u1", "m1")
    second = await resolver.resolve("u1", "m1")

    assert first is not None
    assert first.model_id == "m1"
    assert first.context_window == 128000
    assert first.supports_vision is True
    assert first.scope is ModelScope.PERSONAL
    assert first.llm.supports_images is True
    assert second is not None
    assert second.llm is first.llm
    assert built == ["deepseek-flash"]
    assert repo.get_calls == 1


@pytest.mark.asyncio
async def test_resolve_exposes_model_cached_token_weight(monkeypatch):
    """解析结果透传模型级缓存 token 权重（未配置为 None）"""
    monkeypatch.setattr(
        resolver_module, "create_llm",
        lambda config: _StubLLM(supports_images=True),
    )
    repo = _FakeModelRepo([
        _model(id="weighted", params={"cached_token_weight": 0.25}),
        _model(id="plain"),
    ])
    resolver = _resolver(repo)

    weighted = await resolver.resolve("u1", "weighted")
    plain = await resolver.resolve("u1", "plain")

    assert weighted.cached_token_weight == 0.25
    assert plain.cached_token_weight is None


@pytest.mark.asyncio
async def test_resolve_rejects_other_users_personal_model(monkeypatch):
    monkeypatch.setattr(
        resolver_module, "create_llm",
        lambda config: _StubLLM(supports_images=True),
    )
    repo = _FakeModelRepo([_model()])
    resolver = _resolver(repo)

    with pytest.raises(ModelNotAccessibleError) as exc:
        await resolver.resolve("u2", "m1")

    assert exc.value.code == 46003
    assert repo.get_calls == 1


@pytest.mark.asyncio
async def test_resolve_rejects_disabled_and_missing(monkeypatch):
    monkeypatch.setattr(
        resolver_module, "create_llm",
        lambda config: _StubLLM(supports_images=True),
    )
    repo = _FakeModelRepo([
        _model(id="disabled", enabled=False),
        _model(id="official-vision", scope=ModelScope.OFFICIAL, owner_user_id=None),
    ])
    resolver = _resolver(repo)

    with pytest.raises(ModelNotAccessibleError):
        await resolver.resolve("u1", "disabled")
    with pytest.raises(ModelNotAccessibleError):
        await resolver.resolve("u1", "missing")
    official = await resolver.resolve("u2", "official-vision")
    assert official.model_id == "official-vision"


@pytest.mark.asyncio
async def test_resolve_reloads_after_cache_ttl(monkeypatch):
    monkeypatch.setattr(
        resolver_module, "create_llm",
        lambda config: _StubLLM(supports_images=True),
    )
    repo = _FakeModelRepo([_model()])
    resolver = _resolver(repo)

    await resolver.resolve("u1", "m1")
    # 手动过期缓存，验证 TTL 后回源
    resolver._model_cache["u1:m1"] = (time.monotonic() - 60, _model())
    await resolver.resolve("u1", "m1")

    assert repo.get_calls == 2


@pytest.mark.asyncio
async def test_build_failure_maps_to_not_accessible(monkeypatch):
    def _broken(config):
        raise RuntimeError("bad provider")

    monkeypatch.setattr(resolver_module, "create_llm", _broken)
    resolver = _resolver(_FakeModelRepo([_model()]))

    with pytest.raises(ModelNotAccessibleError) as exc:
        await resolver.resolve("u1", "m1")

    assert exc.value.code == 46003


@pytest.mark.asyncio
async def test_default_resolution_follows_priority(monkeypatch):
    monkeypatch.setattr(
        resolver_module, "create_llm",
        lambda config: _StubLLM(supports_images=True),
    )
    personal = _model(id="p1", display_name="个人默认", is_default=True)
    official_default = _model(
        id="o1", scope=ModelScope.OFFICIAL, owner_user_id=None,
        display_name="官方默认", is_default=True,
    )
    repo = _FakeModelRepo([personal, official_default])
    resolver = _resolver(repo)

    resolved = await resolver.resolve("u1", None)

    assert resolved.model_id == "p1"


@pytest.mark.asyncio
async def test_default_resolution_falls_back_to_official(monkeypatch):
    monkeypatch.setattr(
        resolver_module, "create_llm",
        lambda config: _StubLLM(supports_images=True),
    )
    official = _model(
        id="o1", scope=ModelScope.OFFICIAL, owner_user_id=None,
        display_name="官方模型", is_default=False,
    )
    resolver = _resolver(_FakeModelRepo([official]))

    resolved = await resolver.resolve("u1", None)

    assert resolved.model_id == "o1"


@pytest.mark.asyncio
async def test_no_available_model_raises_not_configured():
    resolver = _resolver(_FakeModelRepo([]))

    with pytest.raises(ModelNotConfiguredError) as exc:
        await resolver.resolve("u1", None)

    assert exc.value.code == 46001


@pytest.mark.asyncio
async def test_default_resolution_skips_role_models(monkeypatch):
    monkeypatch.setattr(
        resolver_module, "create_llm",
        lambda config: _StubLLM(supports_images=True),
    )
    role = _model(
        id="f1", scope=ModelScope.OFFICIAL, owner_user_id=None,
        display_name="问题分类模型", params={"derived_role": "fast"},
    )
    official = _model(
        id="o1", scope=ModelScope.OFFICIAL, owner_user_id=None,
        display_name="官方问答模型",
    )
    resolver = _resolver(_FakeModelRepo([role, official]))

    resolved = await resolver.resolve("u1", None)

    assert resolved.model_id == "o1"


@pytest.mark.asyncio
async def test_explicit_role_model_rejected(monkeypatch):
    monkeypatch.setattr(
        resolver_module, "create_llm",
        lambda config: _StubLLM(supports_images=True),
    )
    role = _model(
        id="f1", scope=ModelScope.OFFICIAL, owner_user_id=None,
        display_name="问题分类模型", params={"derived_role": "fast"},
    )
    resolver = _resolver(_FakeModelRepo([role]))

    with pytest.raises(ModelNotAccessibleError) as exc:
        await resolver.resolve("u1", "f1")

    assert exc.value.code == 46003
