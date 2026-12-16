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

"""查询意图分类器中英关键词快路径"""
from __future__ import annotations

import pytest

from app.domain.agents.classification.query_intent_classifier import (
    QUERY_TYPE_CHITCHAT,
    QUERY_TYPE_COMPLEX,
    QUERY_TYPE_SIMPLE_QA,
    classify_query_type,
    classify_query_with_llm,
)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("你好", QUERY_TYPE_CHITCHAT),
        ("继续", QUERY_TYPE_COMPLEX),
        ("帮我写一个脚本", QUERY_TYPE_COMPLEX),
        ("什么是量子计算", QUERY_TYPE_SIMPLE_QA),
        ("报告.xlsx", QUERY_TYPE_COMPLEX),
    ],
)
def test_chinese_keywords_keep_legacy_behaviour(text: str, expected: str) -> None:
    assert classify_query_type(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Hello!", QUERY_TYPE_CHITCHAT),
        ("hello there", QUERY_TYPE_CHITCHAT),
        ("Thanks a lot", QUERY_TYPE_CHITCHAT),
        ("go ahead", QUERY_TYPE_COMPLEX),
        ("try again", QUERY_TYPE_COMPLEX),
        ("next", QUERY_TYPE_COMPLEX),
        ("Who are you?", QUERY_TYPE_SIMPLE_QA),
        ("What can you do?", QUERY_TYPE_SIMPLE_QA),
        ("please generate a report", QUERY_TYPE_COMPLEX),
        ("Search for the latest news", QUERY_TYPE_COMPLEX),
        ("translate this into French", QUERY_TYPE_COMPLEX),
        ("what is the weather today", QUERY_TYPE_COMPLEX),
    ],
)
def test_english_keywords_are_classified(text: str, expected: str) -> None:
    assert classify_query_type(text) == expected


def test_english_keywords_match_on_word_boundaries() -> None:
    """英文动作词不得命中词内片段（reading 不含 read）"""
    assert classify_query_type("I like reading books") is None
    assert classify_query_type("read the file for me") == QUERY_TYPE_COMPLEX


def test_attachment_forces_complex() -> None:
    assert classify_query_type("你好", has_attachments=True) == QUERY_TYPE_COMPLEX


@pytest.mark.asyncio
async def test_english_greeting_skips_llm_classification() -> None:
    """快路径命中寒暄时不再调用 LLM（llm=None 也能返回）"""
    assert await classify_query_with_llm("Hello!", llm=None) == QUERY_TYPE_CHITCHAT
