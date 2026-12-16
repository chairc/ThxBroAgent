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

"""提示词包在规划、执行与直答链路上的选择与语言块注入"""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from app.application.agents.direct_reply.runner import DirectReplyRunner
from app.application.automation.routines.service import RoutineService
from app.application.memory.extraction.service import MemoryExtractionService
from app.application.skills.service import SkillCatalogService
from app.domain.agents.language import resolve_session_working_language, status_text
from app.domain.agents.orchestration.planner_agent import PlannerAgent
from app.domain.agents.orchestration.planner_react_flow import PlannerReActFlow
from app.domain.agents.orchestration.react_agent import ReActAgent
from app.domain.agents.prompts.registry.packs import PROMPT_PACKS, localize_assistive_prompt
from app.domain.agents.runtime.watchdog_service import WatchdogAssessment, WatchdogService
from app.domain.automation.webhook_semantic_filter import WebhookSemanticFilter
from app.domain.sessions.models.event import MessageEvent
from app.domain.sessions.models.plan import Plan, Step


class _FakeParser:
    """固定返回计划 JSON 的解析器"""

    def __init__(self, payload: dict) -> None:
        self.payload = payload

    async def invoke(self, _: str) -> dict:
        return self.payload


class _BrokenParser:
    async def invoke(self, _: str) -> dict:
        raise ValueError("not json")


def _make_planner(parser: object, queries: list[str]) -> PlannerAgent:
    agent = PlannerAgent.__new__(PlannerAgent)
    agent._memory = None
    agent._prompt_language = None
    agent._json_parser = parser
    agent._build_tools_summary = lambda language=None: ""
    agent._session_id = ""

    async def no_history(limit: int = 10) -> list[str]:
        return []

    agent._recent_user_texts = no_history

    async def fake_invoke(query: str):
        queries.append(query)
        yield MessageEvent(message="{}")

    agent.invoke = fake_invoke
    return agent


def _plan_payload(language: str = "zh") -> dict:
    return {
        "title": "Plan",
        "goal": "goal",
        "language": language,
        "steps": [{"id": "1", "description": "step"}],
        "message": "message",
    }


@pytest.mark.asyncio
async def test_create_plan_uses_english_pack_and_overrides_language(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("REPLY_LANGUAGE_MODE", raising=False)
    queries: list[str] = []
    agent = _make_planner(_FakeParser(_plan_payload("zh")), queries)

    events = [
        event
        async for event in agent.create_plan(
            SimpleNamespace(message="Please summarize this report.", attachments=[])
        )
    ]

    assert events[0].plan.language == "en"
    assert agent._prompt_language == "en"
    assert "You are" in agent._system_prompt
    assert "<working_language>" in queries[0]
    assert "Working language: English" in queries[0]
    assert "Please summarize this report." in queries[0]


@pytest.mark.asyncio
async def test_create_plan_chinese_message_uses_chinese_pack(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("REPLY_LANGUAGE_MODE", raising=False)
    queries: list[str] = []
    agent = _make_planner(_FakeParser(_plan_payload("en")), queries)

    events = [
        event
        async for event in agent.create_plan(
            SimpleNamespace(message="帮我总结这份报告", attachments=[])
        )
    ]

    assert events[0].plan.language == "zh"
    assert agent._prompt_language == "zh"
    assert "<working_language>" in queries[0]
    assert "本次工作语言：中文" in queries[0]


@pytest.mark.asyncio
async def test_create_plan_off_mode_keeps_legacy_behaviour(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("REPLY_LANGUAGE_MODE", "off")
    queries: list[str] = []
    agent = _make_planner(_FakeParser(_plan_payload("zh")), queries)

    events = [
        event
        async for event in agent.create_plan(
            SimpleNamespace(message="Please summarize this report.", attachments=[])
        )
    ]

    assert events[0].plan.language == "zh"
    assert agent._prompt_language is None
    assert "<working_language>" not in queries[0]
    assert "你是" in agent._system_prompt


@pytest.mark.asyncio
async def test_degraded_plan_follows_working_language(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("REPLY_LANGUAGE_MODE", raising=False)
    queries: list[str] = []
    agent = _make_planner(_BrokenParser(), queries)

    events = [
        event
        async for event in agent.create_plan(
            SimpleNamespace(message="Please analyse the attached file.", attachments=[])
        )
    ]

    plan = events[0].plan
    assert plan.language == "en"
    assert plan.message == PlannerAgent._FALLBACK_PLAN_TEXT["en"]
    assert plan.title.startswith("Please analyse")


def test_execution_query_uses_plan_language_pack(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("REPLY_LANGUAGE_MODE", raising=False)
    plan = Plan(title="t", goal="g", language="en", steps=[Step(id="1", description="d")])
    query = ReActAgent._build_execution_query(
        plan, plan.steps[0], SimpleNamespace(message="Do the task", attachments=[])
    )
    assert query.startswith("<working_language>\nWorking language: English")
    assert "English" in query


def test_execution_query_off_mode_has_no_language_block(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REPLY_LANGUAGE_MODE", "off")
    plan = Plan(title="t", goal="g", language="zh", steps=[Step(id="1", description="d")])
    query = ReActAgent._build_execution_query(
        plan, plan.steps[0], SimpleNamespace(message="执行任务", attachments=[])
    )
    assert "<working_language>" not in query


def test_react_agent_switches_system_prompt_per_language() -> None:
    agent = ReActAgent.__new__(ReActAgent)
    agent._prompt_language = None
    agent._system_prompt = ""

    agent._apply_prompt_pack("en")
    assert agent._prompt_language == "en"
    assert agent._system_prompt.startswith(PROMPT_PACKS["en"].system_full())

    agent._apply_prompt_pack("zh")
    assert agent._prompt_language == "zh"
    assert agent._system_prompt.startswith(PROMPT_PACKS["zh"].system_full())


def test_summarize_query_uses_language_pack(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("REPLY_LANGUAGE_MODE", raising=False)
    agent = ReActAgent.__new__(ReActAgent)
    agent._prompt_language = None
    agent._system_prompt = ""

    query = agent._build_summarize_query("  - report.md", "en")

    assert "<working_language>" in query
    assert "Working language: English" in query
    assert agent._prompt_language == "en"
    assert "You are" in agent._system_prompt


def test_summarize_query_off_mode_has_no_language_block(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REPLY_LANGUAGE_MODE", "off")
    agent = ReActAgent.__new__(ReActAgent)
    agent._prompt_language = None
    agent._system_prompt = ""

    query = agent._build_summarize_query("  - report.md", "en")

    assert "<working_language>" not in query
    assert agent._prompt_language is None


@pytest.mark.asyncio
async def test_recent_user_texts_reads_session_events_and_filters_injected() -> None:
    """历史语言取会话事件中的真实用户消息，跳过运行时注入的任务指令"""
    events = [
        {"role": "user", "message": "帮我整理会议纪要"},
        {"role": "assistant", "message": "好的"},
        {"role": "user", "message": "你正在执行任务：整理纪要"},
        {"role": "user", "message": "继续"},
    ]

    class _SessionRepo:
        async def get_recent_dialog_messages(self, session_id: str, limit: int = 200):
            return events

    class _Uow:
        session = _SessionRepo()

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

    agent = PlannerAgent.__new__(PlannerAgent)
    agent._session_id = "s1"
    agent._uow_factory = _Uow

    texts = await agent._recent_user_texts()

    assert texts == ["帮我整理会议纪要", "继续"]


@pytest.mark.asyncio
async def test_continuation_inherits_chinese_from_session_history(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """「继续」无语言信号时按历史用户消息继承中文"""
    monkeypatch.setenv("REPLY_LANGUAGE_MODE", "on")

    async def history(limit: int = 10) -> list[str]:
        return ["帮我整理会议纪要"]

    agent = _make_planner(_FakeParser(_plan_payload("en")), [])
    agent._recent_user_texts = history

    events = [
        event
        async for event in agent.create_plan(
            SimpleNamespace(message="继续", attachments=[])
        )
    ]

    assert events[0].plan.language == "zh"
    assert agent._prompt_language == "zh"


def test_assistive_prompt_gets_language_block(monkeypatch: pytest.MonkeyPatch) -> None:
    """记忆/例程/技能蒸馏提示词按待处理文本追加语言块"""
    monkeypatch.delenv("REPLY_LANGUAGE_MODE", raising=False)
    prompt = localize_assistive_prompt("PROMPT BODY", "Please extract the memory items")

    assert prompt.startswith("<working_language>")
    assert "Working language: English" in prompt
    assert "PROMPT BODY" in prompt


def test_assistive_prompt_off_mode_is_untouched(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REPLY_LANGUAGE_MODE", "off")
    assert localize_assistive_prompt("PROMPT BODY", "Please extract") == "PROMPT BODY"


@pytest.mark.asyncio
async def test_direct_reply_uses_english_prompt_and_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("REPLY_LANGUAGE_MODE", raising=False)
    captured: list[dict] = []

    class _Llm:
        async def invoke(self, **kwargs):
            captured.append(kwargs)
            raise RuntimeError("boom")

    runner = DirectReplyRunner.__new__(DirectReplyRunner)
    runner._llm = _Llm()
    runner._session_id = "s1"

    reply = await runner._generate_reply("Please say hello")

    assert reply.startswith("Sorry")
    content = captured[0]["messages"][0]["content"]
    assert "<working_language>" in content
    assert "Working language: English" in content
    assert "Please say hello" in content


def test_status_text_defaults_to_chinese_when_language_is_none() -> None:
    """无语言（开关关闭/遗留计划）时状态文案与改造前中文逐字一致"""
    assert status_text("prepare_env") == "正在准备运行环境，请稍候..."
    assert status_text("task_running") == "任务执行中，请稍候..."
    assert status_text("summarize_heartbeat") == "正在整理最终结果..."


def test_status_text_follows_language_aliases() -> None:
    assert status_text("prepare_env", "en").startswith("Preparing")
    assert status_text("prepare_env", "zh-CN") == "正在准备运行环境，请稍候..."
    # 未登记语言统一走英文兜底（与提示词包选择一致）
    assert status_text("prepare_env", "ja").startswith("Preparing")


def test_flow_status_text_uses_plan_language() -> None:
    flow = PlannerReActFlow.__new__(PlannerReActFlow)
    flow.plan = Plan(language="en")

    assert flow._status_text("deliverable_retry").startswith("No deliverable file")

    flow.plan = Plan(language="")
    assert flow._status_text("deliverable_retry") == "检测到尚未生成交付物文件,正在补充生成最终报告..."


def test_watchdog_reason_and_notice_follow_language() -> None:
    calls = [("shell", "{}"), ("shell", "{}"), ("shell", "{}")]

    assert WatchdogService._check_tool_repetition(calls).startswith("最近3次工具调用")
    assert WatchdogService._check_tool_repetition(calls, "en").startswith("The last 3 tool calls")

    assessment = WatchdogAssessment(level="terminate", reason="reason")
    assert WatchdogService.build_user_notice(assessment).startswith("执行监督")
    assert WatchdogService.build_user_notice(assessment, "en").startswith("Execution supervision")


def test_watchdog_correction_hint_follows_language() -> None:
    assessment = WatchdogAssessment(level="reprompt", reason="reason")
    assert WatchdogService.build_correction_hint(assessment).startswith("[执行监督提示]")
    assert WatchdogService.build_correction_hint(assessment, "en").startswith("[Execution supervision]")

    replan = WatchdogAssessment(level="force_replan", reason="reason")
    assert WatchdogService.build_correction_hint(replan, "en").startswith(
        "[Execution supervision · forced replan]"
    )


@pytest.mark.asyncio
async def test_watchdog_semantic_prompt_follows_language() -> None:
    captured: list[str] = []
    service = WatchdogService(session_id="s1", fast_llm=_CapturingLlm(captured, "progressing"))

    assert await service._semantic_classify("trajectory", "en") == "progressing"
    assert await service._semantic_classify("trajectory") == "progressing"

    assert captured[0].startswith("You are the supervisor")
    assert captured[1].startswith("你是智能体任务执行监督员")


@pytest.mark.asyncio
async def test_resolve_session_language_inherits_history(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """续接消息按会话历史继承语言；注入的伪用户消息不参与判定"""
    monkeypatch.delenv("REPLY_LANGUAGE_MODE", raising=False)
    events = [
        {"role": "user", "message": "帮我整理会议纪要"},
        {"role": "user", "message": "你正在执行任务：整理纪要"},
        {"role": "assistant", "message": "好的"},
    ]

    class _SessionRepo:
        async def get_recent_dialog_messages(self, session_id: str, limit: int = 200):
            return events

    class _Uow:
        session = _SessionRepo()

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

    assert await resolve_session_working_language(_Uow, "s1", "继续") == "zh"
    assert await resolve_session_working_language(_Uow, "s1", "What next?") == "en"


@pytest.mark.asyncio
async def test_resolve_session_language_off_mode_returns_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("REPLY_LANGUAGE_MODE", "off")

    class _Uow:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

    assert await resolve_session_working_language(_Uow, "s1", "继续") is None


class _CapturingLlm:
    """记录提示词并返回固定内容的假 LLM"""

    def __init__(self, captured: list[str], content: str = "act") -> None:
        self._captured = captured
        self._content = content

    async def invoke(self, **kwargs):
        self._captured.append(kwargs["messages"][0]["content"])
        return {"content": self._content}


@pytest.mark.asyncio
async def test_webhook_filter_prompt_follows_task_language(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("REPLY_LANGUAGE_MODE", raising=False)
    captured: list[str] = []
    webhook_filter = WebhookSemanticFilter(_CapturingLlm(captured))

    await webhook_filter.should_act("nightly", "Check alerts for anomalies", "new alert")
    await webhook_filter.should_act("夜间巡检", "检查告警异常", "新告警")

    assert "You are the event filter" in captured[0]
    assert "你是自动化任务的事件过滤判定器" in captured[1]


@pytest.mark.asyncio
async def test_webhook_filter_off_mode_uses_chinese_prompt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("REPLY_LANGUAGE_MODE", "off")
    captured: list[str] = []
    webhook_filter = WebhookSemanticFilter(_CapturingLlm(captured))

    await webhook_filter.should_act("nightly", "Check alerts", "new alert")

    assert "你是自动化任务的事件过滤判定器" in captured[0]


@pytest.mark.asyncio
async def test_routine_distill_prompt_follows_trajectory_language(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("REPLY_LANGUAGE_MODE", raising=False)
    captured: list[str] = []
    payload = '{"template": "t", "slots": [], "steps_digest": "d", "description": "desc"}'
    service = RoutineService.__new__(RoutineService)
    service._llm_chain = [_CapturingLlm(captured, payload)]

    await service._distill("[user] Please summarize weekly sales", "fallback")
    await service._distill("[user] 帮我总结每周销售", "fallback")

    assert "You are a routine distillation assistant" in captured[0]
    assert "你是例程蒸馏助手" in captured[1]


@pytest.mark.asyncio
async def test_routine_distill_off_mode_uses_chinese_prompt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("REPLY_LANGUAGE_MODE", "off")
    captured: list[str] = []
    payload = '{"template": "t", "slots": [], "steps_digest": "d", "description": "desc"}'
    service = RoutineService.__new__(RoutineService)
    service._llm_chain = [_CapturingLlm(captured, payload)]

    await service._distill("[user] Please summarize weekly sales", "fallback")

    assert "你是例程蒸馏助手" in captured[0]
    assert "<working_language>" not in captured[0]


@pytest.mark.asyncio
async def test_skill_extraction_prompt_follows_source_language(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("REPLY_LANGUAGE_MODE", raising=False)
    captured: list[str] = []
    payload = json.dumps({
        "insufficient": False,
        "name": "demo-skill",
        "description": "demo",
        "content": "x" * 200,
        "tags": [],
    })
    service = SkillCatalogService.__new__(SkillCatalogService)
    service._llm_chain = [_CapturingLlm(captured, payload)]

    await service._distill_draft("周报总结", "帮我总结周报", "先读取数据，再生成表格。")
    await service._distill_draft("CSV cleanup", "How do I clean a csv?", "First load the file.")

    assert "你是技能提炼助手" in captured[0]
    assert "You are a skill extraction assistant" in captured[1]


@pytest.mark.asyncio
async def test_memory_extraction_prompt_follows_dialog_language(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("REPLY_LANGUAGE_MODE", raising=False)
    captured: list[str] = []
    payload = '{"memories": [], "skills": []}'

    class _Llm(_CapturingLlm):
        async def invoke(self, **kwargs):
            self._captured.append(kwargs["messages"][0]["content"])
            return {"content": payload}

    service = MemoryExtractionService.__new__(MemoryExtractionService)

    await service._extract_with_llm(_Llm(captured), "[user] 我喜欢简洁的回答")
    await service._extract_with_llm(_Llm(captured), "[user] I prefer concise answers")

    assert "你是记忆策展助手" in captured[0]
    assert "You are a memory curation assistant" in captured[1]


@pytest.mark.asyncio
async def test_memory_extraction_off_mode_uses_chinese_prompt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("REPLY_LANGUAGE_MODE", "off")
    captured: list[str] = []

    class _Llm(_CapturingLlm):
        async def invoke(self, **kwargs):
            self._captured.append(kwargs["messages"][0]["content"])
            return {"content": '{"memories": [], "skills": []}'}

    service = MemoryExtractionService.__new__(MemoryExtractionService)

    await service._extract_with_llm(_Llm(captured), "[user] I prefer concise answers")

    assert "你是记忆策展助手" in captured[0]
    assert "<working_language>" not in captured[0]


