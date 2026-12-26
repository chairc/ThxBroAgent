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

"""运行期配置来源读取（组合根）行为特征测试。"""
from pathlib import Path

from app.bootstrap.wiring import runtime as runtime_wiring


def test_load_runtime_config_sources_reads_yaml_and_env(
        tmp_path: Path, monkeypatch,
) -> None:
    """config.yaml 段与阶段切换压缩环境变量按原语义读入原始快照"""
    config_file = tmp_path / "config.yaml"
    config_file.write_text(
        "memory_config:\n"
        "  profile: lightweight\n"
        "  context_state_block:\n"
        "    enabled: true\n"
        "    max_chars: 4000\n"
        "tool_loading:\n"
        "  mode: group\n"
        "  groups: [shell, file]\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("APP_CONFIG_FILEPATH", str(config_file))
    monkeypatch.setenv("CONTEXT_STATE_BLOCK_ENABLED", "off")
    monkeypatch.setenv("CONTEXT_STATE_BLOCK_MAX_CHARS", " 3000 ")
    monkeypatch.setenv("TOOL_LOADING_MODE", "full")
    monkeypatch.setenv("TOOL_LOADING_GROUPS", "search, browser")

    sources = runtime_wiring._load_runtime_config_sources()

    assert sources.memory_config["profile"] == "lightweight"
    assert sources.memory_config["context_state_block"] == {
        "enabled": True, "max_chars": 4000,
    }
    assert dict(sources.context_state_block_env) == {
        "enabled": "off", "max_chars": " 3000 ",
    }
    assert sources.tool_loading == {"mode": "group", "groups": ["shell", "file"]}
    assert dict(sources.tool_loading_env) == {
        "mode": "full", "groups": "search, browser",
    }


def test_load_runtime_config_sources_degrades_on_missing_or_invalid_file(
        tmp_path: Path, monkeypatch,
) -> None:
    """配置文件缺失/非法顶层结构时回落空配置段"""
    monkeypatch.setenv("APP_CONFIG_FILEPATH", str(tmp_path / "missing.yaml"))
    monkeypatch.delenv("CONTEXT_STATE_BLOCK_ENABLED", raising=False)
    monkeypatch.delenv("CONTEXT_STATE_BLOCK_MAX_CHARS", raising=False)
    monkeypatch.delenv("TOOL_LOADING_MODE", raising=False)
    monkeypatch.delenv("TOOL_LOADING_GROUPS", raising=False)

    missing = runtime_wiring._load_runtime_config_sources()
    assert dict(missing.memory_config) == {}
    assert dict(missing.tool_loading) == {}
    assert dict(missing.tool_loading_env) == {"mode": "", "groups": ""}

    invalid_file = tmp_path / "invalid.yaml"
    invalid_file.write_text("- just\n- a\n- list\n", encoding="utf-8")
    monkeypatch.setenv("APP_CONFIG_FILEPATH", str(invalid_file))

    invalid = runtime_wiring._load_runtime_config_sources()
    assert dict(invalid.memory_config) == {}
    assert dict(invalid.tool_loading) == {}


def test_load_experiment_config_reads_relative_config_path(
        tmp_path: Path, monkeypatch,
) -> None:
    """experiments.yaml 位于工作目录 config/ 下时按原路径顺序加载"""
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    (config_dir / "experiments.yaml").write_text(
        "exp:\n  enabled: true\n", encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)

    config = runtime_wiring._load_experiment_config()

    assert config == {"exp": {"enabled": True}}


def test_load_experiment_config_returns_none_when_missing(
        tmp_path: Path, monkeypatch,
) -> None:
    """experiments.yaml 缺失时返回 None 交由领域侧降级"""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        Path, "exists",
        lambda self: str(self) == "/app/config/experiments.yaml" and False,
    )

    assert runtime_wiring._load_experiment_config() is None
