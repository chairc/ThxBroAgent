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

"""用户模型视觉能力降级单元测试。

视觉能力由模型配置决定并解析为 LLM `supports_images`；Agent 侧据此不再
构建 image_url 块（既有逻辑），因此这里验证解析链路的最终能力值。
"""
from typing import Any, List

import pytest

from app.application.app_config.catalog import model_resolver as resolver_module
from app.application.app_config.catalog.model_resolver import TurnModelResolver
from app.domain.app_config.models.llm_model import LLMModel, ModelProvider, ModelScope


class _FakeRepo:
    """单模型仓库"""

    def __init__(self, model: LLMModel) -> None:
        self.model = model

    async def get(self, model_id: str):
        return self.model if model_id == self.model.id else None


class _FakeUow:
    """最小 UoW"""

    def __init__(self, repo: _FakeRepo) -> None:
        self.llm_model = repo

    async def __aenter__(self) -> "_FakeUow":
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> bool:
        return False


class _StubLLM:
    """按配置解析视觉能力"""

    def __init__(self, supports_images: bool) -> None:
        self.supports_images = supports_images


@pytest.mark.asyncio
async def test_text_only_model_resolves_without_vision(monkeypatch):
    configs: List[Any] = []

    def _fake_create_llm(config):
        configs.append(config)
        return _StubLLM(supports_images=config.resolved_image_support)

    monkeypatch.setattr(resolver_module, "create_llm", _fake_create_llm)
    model = LLMModel(
        id="m1",
        scope=ModelScope.PERSONAL,
        owner_user_id="u1",
        display_name="纯文本模型",
        provider=ModelProvider.OPENAI,
        base_url="https://api.deepseek.com",
        model_name="deepseek-v4-pro",
        api_key="sk-test",
        supports_vision=False,
    )
    resolver = TurnModelResolver(uow_factory=lambda: _FakeUow(_FakeRepo(model)))

    resolved = await resolver.resolve("u1", "m1")

    assert resolved is not None
    assert resolved.supports_vision is False
    assert resolved.llm.supports_images is False
    assert configs[0].resolved_image_support is False


@pytest.mark.asyncio
async def test_auto_vision_model_keeps_image_capability(monkeypatch):
    monkeypatch.setattr(
        resolver_module, "create_llm",
        lambda config: _StubLLM(supports_images=config.resolved_image_support),
    )
    model = LLMModel(
        id="m2",
        scope=ModelScope.OFFICIAL,
        display_name="视觉模型",
        provider=ModelProvider.GEMINI,
        base_url="https://generativelanguage.googleapis.com",
        model_name="gemini-2.5-pro",
        api_key="gm-test",
        supports_vision="auto",
    )
    resolver = TurnModelResolver(uow_factory=lambda: _FakeUow(_FakeRepo(model)))

    resolved = await resolver.resolve("u1", "m2")

    assert resolved is not None
    assert resolved.supports_vision is True
    assert resolved.llm.supports_images is True
