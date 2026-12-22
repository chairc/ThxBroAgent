#!/usr/bin/env python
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

"""领域侧运行配置消费行为特征测试（默认值、非法配置与缺失配置降级）。"""
from types import SimpleNamespace

import app.domain.ports.runtime.providers as providers
from app.core.config import Settings
from app.domain.agents.tools import loading_mode
from app.domain.experiments.experiment_resolver import (
    _DEFAULT_ADJUSTMENTS,
    _DEFAULT_GROUP,
    ExperimentResolver,
)
from app.domain.memory.models import memory_config


def _register_sources(monkeypatch, **kwargs) -> None:
    """以最小提供者替换运行期配置来源"""
    sources = providers.RuntimeConfigSources(**kwargs)
    monkeypatch.setattr(
        providers, "_providers",
        SimpleNamespace(load_runtime_config_sources=lambda: sources),
    )


def test_memory_defaults_when_provider_unregistered(monkeypatch) -> None:
    """组合根未注册时 memory 配置回落默认值"""
    monkeypatch.setattr(providers, "_providers", None)

    sources = providers.load_runtime_config_sources()

    assert dict(sources.memory_config) == {}
    assert memory_config._resolve_memory_profile(sources.memory_config) == "balanced"
    assert memory_config._resolve_compression_strategy(sources.memory_config) == "auto"
    assert memory_config._resolve_spill_policy(sources.memory_config) == {}


def test_memory_invalid_values_degrade_to_defaults() -> None:
    """非法 profile/strategy 告警并回落默认值，spill 只提取已声明键"""
    section = {
        "profile": "unknown-profile",
        "compression_strategy": "unknown-strategy",
        "spill_hysteresis_ratio": 0.9,
        "ignored_key": 1,
    }

    assert memory_config._resolve_memory_profile(section) == "balanced"
    assert memory_config._resolve_compression_strategy(section) == "auto"
    assert memory_config._resolve_spill_policy(section) == {
        "spill_hysteresis_ratio": 0.9,
    }
    assert memory_config._resolve_memory_profile({}) == "balanced"
    assert memory_config._resolve_compression_strategy({}) == "auto"


def test_memory_valid_profile_and_strategy_resolved() -> None:
    """合法 profile/strategy 透传，阈值按预设切换"""
    profile = memory_config._resolve_memory_profile({"profile": "heavy"})
    strategy = memory_config._resolve_compression_strategy({
        "compression_strategy": "reactive",
    })
    config = memory_config.create_memory_config(
        128000, profile, strategy, spill_hysteresis_ratio=0.9,
    )

    assert profile == "heavy"
    assert strategy == "reactive"
    assert config.proactive_compress_threshold == 0.55
    assert config.compression_strategy == "reactive"
    assert config.spill_hysteresis_ratio == 0.9


def test_context_state_block_reads_file_and_env_override(monkeypatch) -> None:
    """状态块配置：文件打底，环境变量覆盖，max_chars 夹取到硬上限"""
    _register_sources(
        monkeypatch,
        memory_config={
            "context_state_block": {"enabled": "yes", "max_chars": 99999},
        },
        context_state_block_env={"enabled": "", "max_chars": ""},
    )
    from_file = memory_config.load_context_state_block_config()
    assert from_file.enabled is True
    assert from_file.max_chars == 8000

    _register_sources(
        monkeypatch,
        memory_config={
            "context_state_block": {"enabled": True, "max_chars": 4000},
        },
        context_state_block_env={"enabled": "off", "max_chars": " 50 "},
    )
    overridden = memory_config.load_context_state_block_config()
    assert overridden.enabled is False
    assert overridden.max_chars == 200


def test_context_state_block_missing_section_degrades(monkeypatch) -> None:
    """缺失配置段回落默认关闭与 8000 上限"""
    _register_sources(monkeypatch)

    cfg = memory_config.load_context_state_block_config()

    assert cfg.enabled is False
    assert cfg.max_chars == 8000


def test_tool_loading_defaults_and_group_mode(monkeypatch) -> None:
    """工具加载配置：缺失默认 full，按组模式解析包名"""
    _register_sources(monkeypatch)
    assert loading_mode.load_tool_loading_config() == loading_mode.ToolLoadingConfig()

    _register_sources(
        monkeypatch,
        tool_loading={"mode": "group", "groups": ["shell", "file", "shell"]},
    )
    grouped = loading_mode.load_tool_loading_config()
    assert grouped.mode == "group"
    assert grouped.groups == ("shell", "file")
    assert grouped.warning == ""


def test_tool_loading_env_overrides_and_invalid_mode(monkeypatch) -> None:
    """环境变量覆盖文件配置；非法模式告警并回落 full"""
    _register_sources(
        monkeypatch,
        tool_loading={"mode": "group", "groups": ["shell"]},
        tool_loading_env={"mode": " GROUP ", "groups": "search, browser"},
    )
    overridden = loading_mode.load_tool_loading_config()
    assert overridden.mode == "group"
    assert overridden.groups == ("search", "browser")

    _register_sources(
        monkeypatch,
        tool_loading={"mode": "invalid-mode"},
    )
    degraded = loading_mode.load_tool_loading_config()
    assert degraded.mode == "full"
    assert degraded.warning == "unknown_mode:invalid-mode"


def test_experiment_resolver_defaults_when_no_config(monkeypatch) -> None:
    """实验配置缺失时返回默认组与默认预算调整"""
    monkeypatch.setattr(providers, "_providers", None)

    group, adjustments = ExperimentResolver().resolve("session-1")

    assert group == _DEFAULT_GROUP
    assert adjustments == _DEFAULT_ADJUSTMENTS


def test_experiment_resolver_uses_injected_config(monkeypatch) -> None:
    """实验配置由组合根注入：按 split 确定性分配组并返回该组预算"""
    experiment_config = {
        "budget_adjustment_v1": {
            "enabled": True,
            "split": 100,
            "groups": {
                "control": {"research": {"deep_research": 1}},
                "variant_a": {"research": {"deep_research": 2}},
            },
        },
    }
    monkeypatch.setattr(
        providers, "_providers",
        SimpleNamespace(load_experiment_config=lambda: experiment_config),
    )

    control = ExperimentResolver().resolve("session-1")
    assert control == ("control", {"research": {"deep_research": 1}})

    experiment_config["budget_adjustment_v1"]["split"] = 0
    variant = ExperimentResolver().resolve("session-1")
    assert variant == ("variant_a", {"research": {"deep_research": 2}})

    experiment_config["budget_adjustment_v1"]["enabled"] = False
    disabled = ExperimentResolver().resolve("session-1")
    assert disabled == (_DEFAULT_GROUP, _DEFAULT_ADJUSTMENTS)


def test_sandbox_callback_settings_defaults_and_env_override(monkeypatch) -> None:
    """沙箱回调地址与开关走进程配置入口，默认值与旧行为一致"""
    monkeypatch.delenv("SANDBOX_CALLBACK_URL", raising=False)
    monkeypatch.delenv("P11_SANDBOX_CALLBACK_ENABLED", raising=False)
    defaults = Settings(_env_file=None)
    assert defaults.sandbox_callback_url == (
        "http://api:8000/api/internal/sandbox/callback"
    )
    assert defaults.p11_sandbox_callback_enabled is True

    monkeypatch.setenv("SANDBOX_CALLBACK_URL", "http://callback:9000/internal/cb")
    monkeypatch.setenv("P11_SANDBOX_CALLBACK_ENABLED", "false")
    overridden = Settings(_env_file=None)
    assert overridden.sandbox_callback_url == "http://callback:9000/internal/cb"
    assert overridden.p11_sandbox_callback_enabled is False
