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

"""部署级模型解析测试。

覆盖角色记录（问题分类/规划/视觉）与问答主模型的隔离，以及无独立
fast 记录时由主模型派生关闭思考 + low 的轻量档。
"""
import pytest

from app.bootstrap.wiring import models as models_module
from app.bootstrap.wiring.models import _build_deployment
from app.domain.app_config.models.app_config import ThinkingMode
from app.domain.app_config.models.llm_model import LLMModel, ModelProvider, ModelScope


class _StubLLM:
    """捕获配置的 LLM 替身"""

    def __init__(self, config) -> None:
        self.config = config


class _StubTokenCounter:
    """TokenCounter 替身（避免测试期加载编码器）"""

    def __init__(self, model_name: str) -> None:
        self.model_name = model_name


@pytest.fixture(autouse=True)
def _patch_dependencies(monkeypatch):
    """替换 LLM 构建与 TokenCounter，测试只验证配置选择"""
    monkeypatch.setattr(models_module, "create_llm", lambda config: _StubLLM(config))
    monkeypatch.setattr(models_module, "TokenCounter", _StubTokenCounter)


def _official(**overrides) -> LLMModel:
    """构造官方模型"""
    payload = dict(
        scope=ModelScope.OFFICIAL,
        display_name="问答主模型",
        provider=ModelProvider.OPENAI,
        base_url="https://api.deepseek.com",
        model_name="deepseek-flash",
        api_key="sk-test",
        is_default=True,
        params={"thinking_mode": "enabled", "reasoning_effort": "high"},
    )
    payload.update(overrides)
    return LLMModel(**payload)


def test_fast_tier_is_derived_from_main_when_not_configured():
    bundle = _build_deployment([_official()])

    assert bundle is not None
    assert bundle.fast_llm is not None
    assert bundle.fast_llm.config.thinking_mode is ThinkingMode.DISABLED
    assert bundle.fast_llm.config.reasoning_effort == "low"
    assert bundle.main_llm.config.thinking_mode is ThinkingMode.ENABLED


def test_role_model_does_not_become_main_model():
    role = _official(
        display_name="问题分类模型",
        model_name="deepseek-classifier",
        is_default=False,
        params={
            "derived_role": "fast",
            "thinking_mode": "disabled",
            "reasoning_effort": "low",
        },
    )
    chat = _official(display_name="问答主模型", model_name="deepseek-chat")

    bundle = _build_deployment([role, chat])

    assert bundle is not None
    assert bundle.main_llm.config.model_name == "deepseek-chat"
    assert bundle.fast_llm.config.model_name == "deepseek-classifier"
    assert bundle.fast_llm.config.thinking_mode is ThinkingMode.DISABLED


def test_only_role_model_returns_no_deployment():
    role = _official(
        display_name="问题分类模型",
        is_default=False,
        params={"derived_role": "fast"},
    )

    assert _build_deployment([role]) is None
