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

"""中文提示词源哈希锁

中文提示词是唯一母版，英文包按中文逐段改写。本模块记录各中文源单元的哈希：
中文改动后哈希变化，门禁测试失败，提示开发者先同步英文再刷新基线：

    python -m app.domain.agents.prompts.registry.manifest --sync
"""
from __future__ import annotations

import argparse
import hashlib
import inspect
import json
from pathlib import Path

from app.domain.agents.prompts.zh import planner as planner_prompts
from app.domain.agents.prompts.zh import react as react_prompts
from app.domain.agents.prompts.zh import system as system_prompts
from app.domain.agents.prompts.fragments import (
    attachments,
    automation,
    data_tools,
    delivery,
    execution,
    skills,
    watchdog,
)

MANIFEST_PATH = Path(__file__).with_name("prompt_manifest.json")

_FRAGMENT_MODULES = (attachments, automation, data_tools, delivery, execution, skills, watchdog)


def collect_source_units() -> dict[str, str]:
    """收集中文提示词源文本

    Returns:
        单元名到中文源文本的映射（含主提示词与全部 ``_ZH`` 片段）
    """
    units: dict[str, str] = {
        "system_core": system_prompts.get_system_prompt_core_source(),
        "system_execution_extra": system_prompts.SYSTEM_PROMPT_EXECUTION_EXTRA,
        "planner_system": planner_prompts.PLANNER_SYSTEM_PROMPT,
        "react_system": react_prompts.REACT_SYSTEM_PROMPT,
        "create_plan": planner_prompts.CREATE_PLAN_PROMPT,
        "update_plan": planner_prompts.UPDATE_PLAN_PROMPT,
        "execution": react_prompts.EXECUTION_PROMPT,
        "summarize": react_prompts.SUMMARIZE_PROMPT,
        "direct_reply": react_prompts.DIRECT_REPLY_PROMPT,
    }
    for module in _FRAGMENT_MODULES:
        module_name = module.__name__.rsplit(".", 1)[-1]
        for name, value in inspect.getmembers(module):
            if name.endswith("_ZH") and isinstance(value, str):
                units[f"{module_name}.{name}"] = value
    return units


def compute_hash(text: str) -> str:
    """计算中文源文本哈希（忽略行尾空白与首尾空行，避免格式微调触发同步）"""
    normalized = "\n".join(line.rstrip() for line in text.strip().splitlines())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def compute_hashes() -> dict[str, str]:
    """计算全部中文源单元的最新哈希"""
    return {name: compute_hash(text) for name, text in collect_source_units().items()}


def load_hashes() -> dict[str, str]:
    """读取已登记的基线哈希"""
    if not MANIFEST_PATH.exists():
        return {}
    return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))


def stale_units() -> list[str]:
    """返回中文源已变化、需要同步英文的单元名"""
    baseline = load_hashes()
    return sorted(name for name, digest in compute_hashes().items() if baseline.get(name) != digest)


def sync() -> dict[str, str]:
    """把当前中文源哈希写入基线文件（仅在英文同步完成后执行）"""
    hashes = compute_hashes()
    MANIFEST_PATH.write_text(
        json.dumps(dict(sorted(hashes.items())), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return hashes


def main() -> int:
    """命令行入口：``--sync`` 刷新基线，否则列出待同步单元"""
    parser = argparse.ArgumentParser(description="中文提示词源哈希锁")
    parser.add_argument("--sync", action="store_true", help="把当前中文源哈希写入基线")
    args = parser.parse_args()

    if args.sync:
        hashes = sync()
        print(f"已刷新 {len(hashes)} 个中文源单元哈希 → {MANIFEST_PATH.name}")
        return 0

    stale = stale_units()
    if not stale:
        print("中文提示词源与基线一致")
        return 0
    print("以下中文源单元已变更，请同步英文提示词后执行 --sync：")
    for name in stale:
        print(f"  - {name}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
