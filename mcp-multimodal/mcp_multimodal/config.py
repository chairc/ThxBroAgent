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

"""
@File    : config.py
多模态MCP服务配置 - 支持YAML文件与环境变量覆盖
"""
import os
from typing import Optional

from pydantic import BaseModel, Field


class MultimodalConfig(BaseModel):
    base_url: str = Field(default="https://open.bigmodel.cn/api/paas/v4/")
    api_key: str = Field(default="")
    vl_model: str = Field(default="glm-5.3-flash")
    image_model: str = Field(default="cogview-4")
    asr_model: str = Field(default="glm-asr-2512")
    max_tokens: int = Field(default=4096)
    temperature: float = Field(default=0.7)


class ScreenshotConfig(BaseModel):
    width: int = Field(default=1280, description="截图视口宽度")
    height: int = Field(default=800, description="截图视口高度")
    timeout_ms: int = Field(default=30000, description="页面加载超时(毫秒)")
    full_page: bool = Field(default=False, description="是否全页截图")


class ServerConfig(BaseModel):
    host: str = Field(default="0.0.0.0")
    port: int = Field(default=9100)


class AppConfig(BaseModel):
    multimodal: MultimodalConfig = Field(default_factory=MultimodalConfig)
    screenshot: ScreenshotConfig = Field(default_factory=ScreenshotConfig)
    server: ServerConfig = Field(default_factory=ServerConfig)

    @classmethod
    def from_yaml(cls, filepath: str = "config.yaml") -> "AppConfig":
        import yaml
        if not os.path.exists(filepath):
            return cls()
        with open(filepath, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        # 忽略已废弃的配置节,保证旧配置文件向后兼容
        data.pop("file_store", None)
        return cls(**data)

    @classmethod
    def load(cls, filepath: Optional[str] = None) -> "AppConfig":
        """加载配置: 默认值 -> YAML -> 环境变量覆盖"""
        config = cls.from_yaml(filepath) if filepath else cls.from_yaml()

        def override(target: str, name: str, env: str, caster=str) -> None:
            section = getattr(config, target)
            value = os.getenv(env)
            if value is not None and value != "":
                setattr(section, name, caster(value))

        override("multimodal", "base_url", "MULTIMODAL_BASE_URL")
        override("multimodal", "api_key", "MULTIMODAL_API_KEY")
        override("multimodal", "vl_model", "MULTIMODAL_VL_MODEL")
        override("multimodal", "image_model", "MULTIMODAL_IMAGE_MODEL")
        override("multimodal", "asr_model", "MULTIMODAL_ASR_MODEL")
        override("server", "host", "MCP_SERVER_HOST")
        override("server", "port", "MCP_SERVER_PORT", int)
        return config
