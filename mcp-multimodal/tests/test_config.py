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

from mcp_multimodal.config import AppConfig


def test_defaults() -> None:
    config = AppConfig()
    assert config.server.port == 9100
    assert config.multimodal.api_key == ""
    assert config.multimodal.vl_model == "glm-5.3-flash"
    assert config.screenshot.width == 1280


def test_load_from_yaml(tmp_path) -> None:
    path = tmp_path / "config.yaml"
    path.write_text(
        "multimodal:\n  api_key: from-yaml\nserver:\n  port: 9999\n",
        encoding="utf-8",
    )

    config = AppConfig.load(str(path))

    assert config.multimodal.api_key == "from-yaml"
    assert config.server.port == 9999


def test_env_override(monkeypatch, tmp_path) -> None:
    path = tmp_path / "config.yaml"
    path.write_text(
        "multimodal:\n  api_key: from-yaml\n  vl_model: yaml-model\n"
        "server:\n  port: 9100\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("MULTIMODAL_API_KEY", "from-env")
    monkeypatch.setenv("MULTIMODAL_VL_MODEL", "env-model")
    monkeypatch.setenv("MCP_SERVER_PORT", "9200")

    config = AppConfig.load(str(path))

    assert config.multimodal.api_key == "from-env"
    assert config.multimodal.vl_model == "env-model"
    assert config.server.port == 9200


def test_missing_yaml_falls_back_to_defaults(tmp_path) -> None:
    config = AppConfig.load(str(tmp_path / "missing.yaml"))
    assert config.server.port == 9100
    assert isinstance(config.model_dump(), dict)
