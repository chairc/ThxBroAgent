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

"""中英提示词包一致性与英文纯净度门禁"""
from __future__ import annotations

import inspect
import re

import pytest

from app.domain.agents.prompts.zh import react as zh_react
from app.domain.agents.prompts.zh import system as zh_system
from app.domain.agents.prompts.en import planner as en_planner
from app.domain.agents.prompts.en import react as en_react
from app.domain.agents.prompts.en import system as en_system
from app.domain.agents.prompts.fragments import (
    attachments,
    automation,
    data_tools,
    delivery,
    execution,
    skills,
    watchdog,
)
from app.domain.agents.prompts.registry.packs import PROMPT_PACKS

_CJK = re.compile(r"[\u4e00-\u9fff]")
_PLACEHOLDER = re.compile(r"\{([a-z_][a-z0-9_]*)\}")

# 机器契约字面量：运行时注入或正则解析，翻译会导致识别失效，因此不受「无中文」约束
_CONTRACT_LITERALS = (
    "[系统提示]",
    "[执行面更新]",
    "文件存在:",
    "内容包含:",
    "关键词",
)
_ATTACHMENT_HINT = re.compile(r"\[附件技能提示:[^\]]*\]")


def _strip_contract_literals(text: str) -> str:
    """移除机器契约字面量后再做中文残留判定"""
    stripped = _ATTACHMENT_HINT.sub("", text)
    for literal in _CONTRACT_LITERALS:
        stripped = stripped.replace(literal, "")
    return stripped


def _has_unexpected_cjk(text: str) -> bool:
    return bool(_CJK.search(_strip_contract_literals(text)))

_TEMPLATE_FIELDS = (
    "planner_system",
    "react_system",
    "create_plan",
    "update_plan",
    "execution",
    "summarize",
    "direct_reply",
)


def _placeholders(template: str) -> set[str]:
    return set(_PLACEHOLDER.findall(template))


def _english_fragments() -> dict[str, str]:
    units: dict[str, str] = {}
    for module in (attachments, automation, data_tools, delivery, execution, skills, watchdog):
        for name, value in inspect.getmembers(module):
            if name.endswith("_EN") and isinstance(value, str):
                units[f"{module.__name__.rsplit('.', 1)[-1]}.{name}"] = value
    return units


def test_both_packs_registered() -> None:
    assert set(PROMPT_PACKS) == {"zh", "en"}
    assert PROMPT_PACKS["en"].language == "en"
    assert PROMPT_PACKS["en"].fragments_suffix == "_EN"


@pytest.mark.parametrize("field", _TEMPLATE_FIELDS)
def test_placeholder_sets_match(field: str) -> None:
    """同名模板的中英占位符必须完全一致"""
    zh_template = getattr(PROMPT_PACKS["zh"], field)
    en_template = getattr(PROMPT_PACKS["en"], field)
    assert _placeholders(zh_template) == _placeholders(en_template), field


def test_system_prompt_placeholders_match() -> None:
    assert _placeholders(zh_system.get_system_prompt_core_source()) == _placeholders(
        en_system.get_system_prompt_core_source()
    )


@pytest.mark.parametrize("field", _TEMPLATE_FIELDS)
def test_english_templates_have_no_cjk(field: str) -> None:
    assert not _has_unexpected_cjk(getattr(PROMPT_PACKS["en"], field)), field


def test_english_prompts_have_no_cjk() -> None:
    assert not _has_unexpected_cjk(en_system.get_system_prompt_core_source())
    assert not _has_unexpected_cjk(en_planner.CREATE_PLAN_PROMPT)
    assert not _has_unexpected_cjk(en_react.SUMMARIZE_PROMPT)


def test_machine_contract_literals_are_preserved() -> None:
    """运行时标记与判据前缀必须保持原样，不能被翻译"""
    en_prompt = en_system.get_system_prompt_core_source() + en_system.SYSTEM_PROMPT_EXECUTION_EXTRA
    assert "[系统提示]" in en_prompt
    assert "[执行面更新]" in en_prompt
    assert "文件存在:" in en_planner.CREATE_PLAN_PROMPT


def test_english_fragments_are_complete_and_clean() -> None:
    """每个 _ZH 片段都有同名 _EN，且英文片段不残留中文（契约字面量除外）"""
    fragments = _english_fragments()
    assert fragments
    for name, text in fragments.items():
        assert not _has_unexpected_cjk(text), name


def test_fragment_pairs_have_same_count() -> None:
    """片段数量中英一致（README 约定）"""
    cn_count = sum(
        1
        for module in (attachments, automation, data_tools, delivery, execution, skills, watchdog)
        for name, value in inspect.getmembers(module)
        if name.endswith("_ZH") and isinstance(value, str)
    )
    en_count = len(_english_fragments())
    assert cn_count == en_count


def test_english_pack_templates_are_not_empty() -> None:
    pack = PROMPT_PACKS["en"]
    for field in _TEMPLATE_FIELDS:
        assert getattr(pack, field).strip(), field
    assert pack.system_core().strip()
