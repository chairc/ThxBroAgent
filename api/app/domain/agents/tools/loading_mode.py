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

"""U7 工具加载模式配置

默认 mode=full：不裁剪任何工具包，装配结果与改动前逐项一致。
切换为 group 时只装载 TOOL_LOADING_GROUPS 列出的工具包；若过滤后为空，
由装配层回退 full 并记录 degraded_reason（不允许"打开了但一个工具都没有"）。

配置来源（env 优先）：
- config.yaml: tool_loading.mode / tool_loading.groups
- 环境变量: TOOL_LOADING_MODE / TOOL_LOADING_GROUPS（逗号分隔）

非法值一律回落 full，配置错误不影响启动。
"""
import logging
import os
from dataclasses import dataclass
from typing import Tuple

import yaml

logger = logging.getLogger(__name__)

MODE_FULL = "full"
MODE_GROUP = "group"
VALID_MODES = (MODE_FULL, MODE_GROUP)


@dataclass(frozen=True)
class ToolLoadingConfig:
    """工具加载配置（默认 full = 与现状逐行为一致）"""

    mode: str = MODE_FULL
    groups: Tuple[str, ...] = ()
    # 配置层发现的问题（非法 mode / 未知包名），由装配层决定是否降级
    warning: str = ""


def _parse_groups(raw) -> Tuple[str, ...]:
    """解析工具包名列表：支持 YAML list 与逗号分隔字符串"""
    if isinstance(raw, str):
        items = raw.split(",")
    elif isinstance(raw, (list, tuple)):
        items = raw
    else:
        return ()
    out = []
    for item in items:
        name = str(item).strip()
        if name and name not in out:
            out.append(name)
    return tuple(out)


def load_tool_loading_config() -> ToolLoadingConfig:
    """读取工具加载配置（config.yaml 打底，环境变量覆盖）

    读取失败/值非法返回默认 full，不抛异常。
    """
    file_conf = {}
    try:
        config_path = os.environ.get("APP_CONFIG_FILEPATH", "config.yaml")
        with open(config_path, "r", encoding="utf-8") as f:
            loaded = yaml.safe_load(f) or {}
        file_conf = (loaded.get("tool_loading", {}) or {})
        if not isinstance(file_conf, dict):
            file_conf = {}
    except Exception:
        file_conf = {}

    mode = str(file_conf.get("mode", MODE_FULL)).strip().lower()
    groups = _parse_groups(file_conf.get("groups", ()))
    warning = ""

    env_mode = os.environ.get("TOOL_LOADING_MODE", "").strip().lower()
    if env_mode:
        mode = env_mode
    env_groups = os.environ.get("TOOL_LOADING_GROUPS", "").strip()
    if env_groups:
        groups = _parse_groups(env_groups)

    if mode not in VALID_MODES:
        warning = f"unknown_mode:{mode}"
        logger.warning("Invalid tool loading mode (%s), falling back to full", mode)
        mode = MODE_FULL

    return ToolLoadingConfig(mode=mode, groups=groups, warning=warning)
