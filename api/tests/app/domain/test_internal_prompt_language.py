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

"""内部提示词（意图/任务类型/技能判定/话题切换/重排/例程渲染）中英对照选择"""
from __future__ import annotations

from datetime import datetime
from types import SimpleNamespace

import pytest

from app.domain.agents.classification.query_intent_classifier import classify_query_with_llm
from app.domain.agents.classification.skill_extract_judge import should_suggest_skill_extraction
from app.domain.agents.classification.task_type_classifier import classify_with_llm
from app.domain.agents.language import pick_localized
from app.domain.agents.orchestration.planner_react_flow import PlannerReActFlow
from app.domain.agents.retrieval.llm_rerank import LLMReranker
from app.domain.automation.routine_renderer import render_routine_template
from app.domain.sessions.models.message import Message


class _CapturingLlm:
    """记录提示词并返回固定内容的假 LLM"""

    def __init__(self, captured: list[str], content: str) -> None:
        self._captured = captured
        self._content = content

    async def invoke(self, **kwargs):
        self._captured.append(kwargs["messages"][0]["content"])
        return {"content": self._content}


class _FakeParser:
    """固定返回重排编号的 JSON 解析器"""

    async def invoke(self, _: str) -> dict:
        return {"order": [0, 1, 2]}


def test_pick_localized_defaults_to_chinese() -> None:
    assert pick_localized("中文", "English") == "中文"
    assert pick_localized("中文", "English", "zh") == "中文"
    assert pick_localized("中文", "English", "en") == "English"
    assert pick_localized("中文", "English", "auto") == "English"


@pytest.mark.asyncio
async def test_query_intent_llm_prompt_follows_language(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("REPLY_LANGUAGE_MODE", raising=False)
    captured: list[str] = []
    llm = _CapturingLlm(captured, "complex")

    await classify_query_with_llm("帮我处理下这个任务", llm=llm)
    await classify_query_with_llm("handle this task for me", llm=llm)

    assert "将以下用户消息分类" in captured[0]
    assert "Classify the following user message" in captured[1]


@pytest.mark.asyncio
async def test_task_type_llm_prompt_follows_language(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("REPLY_LANGUAGE_MODE", raising=False)
    captured: list[str] = []
    llm = _CapturingLlm(captured, "general")

    await classify_with_llm("帮我看看这个", llm=llm)
    await classify_with_llm("check this out", llm=llm)

    assert "将以下用户消息分类为任务类型" in captured[0]
    assert "Classify the following user message into a task type" in captured[1]


@pytest.mark.asyncio
async def test_skill_judge_prompt_follows_language(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("REPLY_LANGUAGE_MODE", raising=False)
    captured: list[str] = []
    llm = _CapturingLlm(captured, '{"extractable": true}')

    await should_suggest_skill_extraction(
        "如何整理数据", "步骤说明：" + "按流程处理数据并验证结果。" * 12, llm=llm,
    )
    await should_suggest_skill_extraction(
        "How do I clean a CSV?", "First load the file. " + "x" * 150, llm=llm,
    )

    assert "判断下面这轮问答是否值得沉淀" in captured[0]
    assert "Decide whether the following question-answer turn" in captured[1]


@pytest.mark.asyncio
async def test_topic_shift_prompt_follows_message_language(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("REPLY_LANGUAGE_MODE", raising=False)
    captured: list[str] = []

    async def _ensure_memory() -> None:
        return None

    flow = PlannerReActFlow.__new__(PlannerReActFlow)
    flow._planner_llm = _CapturingLlm(captured, "followup")
    flow._session_id = "s1"
    flow.react = SimpleNamespace(_memory=None, _ensure_memory=_ensure_memory)
    session = SimpleNamespace(
        get_latest_plan=lambda: SimpleNamespace(title="周报", goal="汇总周报"),
    )

    await flow._detect_topic_shift(Message(message="继续完善报告"), session)
    await flow._detect_topic_shift(Message(message="Please extend the report"), session)

    assert "判断用户新消息与上一任务的关系" in captured[0]
    assert "Decide the relationship between the user's new message" in captured[1]


@pytest.mark.asyncio
async def test_rerank_prompt_follows_query_language(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("REPLY_LANGUAGE_MODE", raising=False)
    captured: list[str] = []
    reranker = LLMReranker(llm=_CapturingLlm(captured, "{}"), json_parser=_FakeParser())
    items = [{"text": "a"}, {"text": "b"}, {"text": "c"}]
    getter = lambda item: item["text"]  # noqa: E731

    await reranker.rerank("库存数据", items, top_k=3, text_getter=getter)
    await reranker.rerank("inventory data", items, top_k=3, text_getter=getter)

    assert "你是检索结果重排器" in captured[0]
    assert "You are a retrieval result re-ranker" in captured[1]


def test_routine_renderer_follows_template_language(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("REPLY_LANGUAGE_MODE", raising=False)
    now = datetime(2026, 11, 30)  # Monday

    zh, _ = render_routine_template("请总结{{period}}的报告-{{weekday}}", {"period": ""}, {}, now)
    en, _ = render_routine_template("Summarize {{period}} - {{weekday}}", {"period": ""}, {}, now)

    assert "周一" in zh and "[例程槽位提示]" in zh
    assert "Monday" in en and "[Routine slot hint]" in en


def test_routine_renderer_off_mode_stays_chinese(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REPLY_LANGUAGE_MODE", "off")
    now = datetime(2026, 11, 30)

    en, _ = render_routine_template("Summarize {{period}} - {{weekday}}", {"period": ""}, {}, now)

    assert "周一" in en and "[例程槽位提示]" in en


@pytest.mark.asyncio
async def test_internal_prompts_off_mode_use_chinese(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REPLY_LANGUAGE_MODE", "off")
    captured: list[str] = []
    llm = _CapturingLlm(captured, "complex")

    await classify_query_with_llm("handle this task for me", llm=llm)
    await classify_with_llm("check this out", llm=llm)

    assert "将以下用户消息分类" in captured[0]
    assert "将以下用户消息分类为任务类型" in captured[1]
