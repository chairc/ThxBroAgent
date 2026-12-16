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

"""提示词包登记与中文源哈希门禁"""
from __future__ import annotations

from app.domain.agents.prompts.registry.manifest import (
    collect_source_units,
    compute_hash,
    stale_units,
)
from app.domain.agents.prompts.registry.packs import FALLBACK_PACK, PROMPT_PACKS, get_prompt_pack

_REQUIRED_TEMPLATES = (
    "planner_system",
    "react_system",
    "create_plan",
    "update_plan",
    "execution",
    "summarize",
    "direct_reply",
)


def test_chinese_pack_is_registered() -> None:
    assert "zh" in PROMPT_PACKS
    pack = PROMPT_PACKS["zh"]
    assert pack.language == "zh"
    assert pack.fragments_suffix == "_ZH"


def test_pack_templates_are_populated() -> None:
    pack = PROMPT_PACKS["zh"]
    for name in _REQUIRED_TEMPLATES:
        assert getattr(pack, name).strip(), f"{name} 不应为空"
    assert "中文" in pack.system_core()
    assert pack.system_full().startswith(pack.system_core())


def test_fallback_pack_is_registered() -> None:
    assert FALLBACK_PACK in PROMPT_PACKS


def test_get_prompt_pack_returns_registered_pack() -> None:
    assert get_prompt_pack("zh") is PROMPT_PACKS["zh"]
    assert get_prompt_pack(None).language == FALLBACK_PACK


def test_manifest_covers_main_prompts_and_fragments() -> None:
    units = collect_source_units()
    assert {
        "system_core",
        "planner_system",
        "react_system",
        "create_plan",
        "update_plan",
        "execution",
        "summarize",
        "direct_reply",
    } <= set(units)
    assert any(name.endswith("_ZH") for name in units)
    assert len(units) >= 40


def test_manifest_is_in_sync() -> None:
    """中文源变更后必须同步英文并执行 manifest --sync"""
    assert stale_units() == []


def test_hash_ignores_trailing_whitespace() -> None:
    assert compute_hash("a\nb  \n\n") == compute_hash("a\nb")


def test_hash_changes_with_content() -> None:
    assert compute_hash("中文规则") != compute_hash("中文规则（改）")
