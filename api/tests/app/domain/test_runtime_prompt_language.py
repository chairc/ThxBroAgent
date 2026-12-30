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

"""运行期注入指令按工作语言渲染（系统提示块 / 工具提示 / 前序步骤上下文）"""
from __future__ import annotations

import inspect

import pytest

from app.domain.agents.context.step_context_builder import build_prior_steps_context
from app.domain.agents.delivery.batch_verifier import (
    get_consolidation_guidance,
    verify_batch_completeness,
)
from app.domain.agents.delivery.failure_guidance import (
    apply_guidance,
    build_guidance,
    inbound_suggestion,
)
from app.domain.agents.delivery.tool_call_verifier import build_missing_tool_error
from app.domain.agents.language import (
    active_language,
    reset_active_language,
    set_active_language,
)
from app.domain.agents.orchestration.planner_react_flow import PlannerReActFlow
from app.domain.agents.orchestration.react_agent import ReActAgent
from app.domain.agents.runtime.execution_env import ExecutionEnvSnapshot, build_env_hint_blocks
from app.domain.agents.tools.local_shell import _build_no_hit_guidance
from app.domain.agents.tools.mcp import _build_backoff_hint
from app.domain.agents.tools.async_handle import (
    build_async_wake_message,
    build_suspend_tool_result,
    build_user_visible_wait_notice,
)
from app.application.sessions.worker.service import build_worker_report
from app.domain.sessions.models.event import ErrorEvent
from app.domain.sessions.models.message import Message
from app.domain.sessions.models.plan import ExecutionStatus, Plan, Step


def test_active_language_isolated_by_token() -> None:
    assert active_language() is None
    token = set_active_language("en")
    assert active_language() == "en"
    reset_active_language(token)
    assert active_language() is None


def test_execution_env_hint_follows_language() -> None:
    snapshot = ExecutionEnvSnapshot(prefer_local=True, node_online=True, client_origin="web")

    zh = build_env_hint_blocks(snapshot)
    en = build_env_hint_blocks(snapshot, "en")

    assert "[执行面更新]" in zh and "[Execution environment update]" not in zh
    assert "[Execution environment update]" in en and "[执行面更新]" not in en


def test_consolidation_and_missing_tool_error_follow_language() -> None:
    zh_hint = get_consolidation_guidance("导出50条记录")
    en_hint = get_consolidation_guidance("导出50条记录", "en")
    assert "[合并引导]" in zh_hint
    assert "[Consolidation hint]" in en_hint

    assert "疑似工具调用幻觉" in build_missing_tool_error("列出文件")
    assert "possible tool-call hallucination" in build_missing_tool_error("列出文件", "en")


def test_prior_steps_context_follows_language() -> None:
    done = Step(id="1", description="读取数据", status=ExecutionStatus.COMPLETED, result="完成")
    current = Step(id="2", description="分析数据")
    plan = Plan(title="T", goal="G", language="en", steps=[done, current])

    en = build_prior_steps_context(plan, current, context_type="execution", language="en")
    zh = build_prior_steps_context(plan, current, context_type="execution")

    assert "Prior steps completed" in en and "Step 1 (completed)" in en
    assert "前序步骤完成情况" in zh and "步骤1(已完成)" in zh


def test_execution_query_uses_english_injected_text(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("REPLY_LANGUAGE_MODE", raising=False)
    done = Step(id="1", description="read data", status=ExecutionStatus.COMPLETED, result="done")
    current = Step(id="2", description="check the weather forecast for Beijing")
    plan = Plan(title="T", goal="G", language="en", steps=[done, current])

    query = ReActAgent._build_execution_query(plan, current, Message(message="check weather"))

    assert "Prior steps completed" in query
    assert "Current step:" in query
    assert "当前步骤" not in query
    assert "[System hint] This step involves a specialized capability" in query


def test_mcp_backoff_hint_follows_language() -> None:
    token = set_active_language("en")
    try:
        assert "[System hint]" in _build_backoff_hint(3, "mcp_export")
        assert "[系统提示]" not in _build_backoff_hint(3, "mcp_export")
    finally:
        reset_active_language(token)

    assert "[系统提示]" in _build_backoff_hint(3, "mcp_export")


def test_local_shell_no_hit_guidance_follows_language() -> None:
    token = set_active_language("en")
    try:
        en = _build_no_hit_guidance("report", {"files": 0})
    finally:
        reset_active_language(token)

    assert "No matching file" in en
    assert "未在用户本机授权目录" in _build_no_hit_guidance("report", {"files": 0})


def test_async_handle_messages_follow_language() -> None:
    token = set_active_language("en")
    try:
        suspend = build_suspend_tool_result("t1")
        wake = build_async_wake_message([{"task_id": "t1", "success": True, "message": "ok"}])
        notice = build_user_visible_wait_notice([{"task_id": "t1"}])
    finally:
        reset_active_language(token)

    assert "still running" in suspend.message
    assert "Background task completed" in wake
    assert "Background tasks (t1)" in notice
    assert "后台任务" in build_suspend_tool_result("t1").message


def test_flow_language_prefers_plan() -> None:
    flow = PlannerReActFlow.__new__(PlannerReActFlow)
    flow.plan = Plan(language="en")
    flow._working_language = "zh"
    assert flow._language() == "en"

    flow.plan = Plan(language="")
    assert flow._language() == "zh"

    flow._working_language = None
    assert flow._language() is None


def test_failure_guidance_follows_language() -> None:
    zh_hint, zh_actions = build_guidance("TASK_TIMEOUT")
    en_hint, en_actions = build_guidance("TASK_TIMEOUT", language="en")

    assert "没有任何进展事件" in zh_hint
    assert "No progress event arrived" in en_hint
    assert [a.action for a in zh_actions] == [a.action for a in en_actions]

    en_bot_hint, _ = build_guidance(
        "BOT_UNAVAILABLE", bot_reason="bot_missing", language="en",
    )
    assert "has been deleted" in en_bot_hint


def test_apply_guidance_english_for_enabled_card(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FAILURE_CARD_ENABLED", "on")
    event = apply_guidance(
        ErrorEvent(error="boom", error_code="TASK_TIMEOUT"), language="en",
    )
    assert event.hint and "No progress event arrived" in event.hint
    assert event.actions


def test_inbound_suggestion_follows_language_and_keeps_action() -> None:
    zh_hint, zh_action = inbound_suggestion("A2A_RATE_LIMITED")
    zh_locale_hint, _ = inbound_suggestion("A2A_RATE_LIMITED", language="zh-CN")
    en_hint, en_action = inbound_suggestion("A2A_RATE_LIMITED", language="en-US")

    assert "1 分钟" in zh_hint and zh_locale_hint == zh_hint
    assert "1 minute" in en_hint
    assert zh_action == en_action == "retry_later"


def test_inbound_suggestion_unknown_code_falls_back() -> None:
    zh_hint, action = inbound_suggestion("A2A_NOT_REGISTERED")
    en_hint, _ = inbound_suggestion("A2A_NOT_REGISTERED", language="en")

    assert "联系管理员" in zh_hint
    assert "contact the administrator" in en_hint
    assert action == "retry_later"


def test_worker_report_follows_language_and_keeps_chinese_default() -> None:
    files = [
        {"filename": "report.docx", "parent_path": "/home/ubuntu/report.docx"},
        {"filename": "data.csv", "key": "oss/data.csv"},
    ]
    zh = build_worker_report("生成报告", False, "缺少数据源", files, "s-1")
    en = build_worker_report("Generate report", False, "Missing data source", files, "s-1", "en")

    assert "[Worker✗ 失败]" in zh
    assert "已复制到主沙箱" in zh and "已同步OSS" in zh
    assert "该子任务未完成" in zh
    assert "(Worker会话ID: s-1)" in zh

    assert "[Worker✗ failed]" in en
    assert "[Worker✓ completed]" in build_worker_report(
        "Generate report", True, "done", [], "s-1", "en",
    )
    assert "copied to the parent sandbox" in en and "synced to OSS" in en
    assert "This subtask is incomplete" in en
    assert "(Worker session ID: s-1)" in en

    # 开关关闭(language=None)逐字保持改造前中文
    assert zh == (
        "[Worker✗ 失败] 生成报告\n缺少数据源\n交付物:\n"
        "- report.docx(已复制到主沙箱: /home/ubuntu/report.docx,可直接读取/整合)\n"
        "- data.csv(已同步OSS, key=oss/data.csv)\n"
        "(该子任务未完成,请基于失败原因决策: 重试委派/主会话接管/调整方案)\n"
        "(Worker会话ID: s-1)"
    )


def test_batch_completeness_guidance_follows_language() -> None:
    step = Step(id="1", description="生成5个文件报告", status=ExecutionStatus.RUNNING)
    ok_zh, zh_guidance = verify_batch_completeness(step)
    ok_en, en_guidance = verify_batch_completeness(step, "en")

    assert ok_zh is False and ok_en is False
    assert "批量任务完整性校验未通过" in zh_guidance
    assert "Batch completeness check failed" in en_guidance


def test_skills_prompt_recent_block_follows_language(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.domain.skills.cache.prompt_cache import SkillsPromptCache

    class _FakeSkillService:
        def stat_fingerprint(self) -> str:
            return "fp"

        def get_recent_skills(self, session_id: str) -> list[str]:
            return ["pdf", "excel"]

    monkeypatch.setattr(SkillsPromptCache, "_base_prompt", "<skills_index>base</skills_index>")
    monkeypatch.setattr(SkillsPromptCache, "_base_prompt_en", "<skills_index>base-en</skills_index>")
    monkeypatch.setattr(SkillsPromptCache, "_skill_service", _FakeSkillService())
    monkeypatch.setattr(SkillsPromptCache, "_fingerprint", "fp")
    monkeypatch.setattr(SkillsPromptCache, "_rebuilding", False)

    zh = SkillsPromptCache.get_prompt("s1")
    en = SkillsPromptCache.get_prompt("s1", "en")

    assert "<skills_index>base\n" in zh
    assert "<skills_index>base-en\n" in en
    assert "## 最近使用的Skills" in zh and "本对话最近使用" in zh
    assert "## Recently used Skills" in en and "Used in this conversation" in en
    assert "`pdf`" in en and "`excel`" in en


def test_flow_refresh_skills_prompt_updates_agents(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.domain.agents.orchestration import planner_react_flow as prf

    class _FakeAgent:
        _skills_prompt = ""
        _prompt_language = "zh"

    flow = PlannerReActFlow.__new__(PlannerReActFlow)
    flow._session_id = "s1"
    flow.planner = _FakeAgent()
    flow.react = _FakeAgent()
    monkeypatch.setattr(
        prf.SkillsPromptCache, "get_prompt",
        lambda session_id=None, language=None: f"SKILLS:{language}",
    )

    flow._refresh_skills_prompt("en")

    assert flow.planner._skills_prompt == "SKILLS:en"
    assert flow.react._skills_prompt == "SKILLS:en"
    assert flow.planner._prompt_language is None and flow.react._prompt_language is None


def test_tool_result_messages_follow_language() -> None:
    from app.domain.agents.tools.a2a import A2ATool
    from app.domain.agents.tools.tool_approval import ToolApprovalGate

    token = set_active_language("en")
    try:
        _, en_err = A2ATool._validate_delegate_tasks([])
        denied = ToolApprovalGate._denied_result("shell_execute").message
        refused = ToolApprovalGate._refused_result("shell_execute").message
    finally:
        reset_active_language(token)

    assert "non-empty array" in en_err
    assert "[Bot policy block]" in denied
    assert "explicitly refused" in refused
    # 关闭态/无语言上下文保持中文原文
    assert "非空数组" in A2ATool._validate_delegate_tasks([])[1]
    assert "[Bot 策略拦截]" in ToolApprovalGate._denied_result("shell_execute").message


@pytest.mark.asyncio
async def test_skills_index_body_follows_language(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.domain.skills.services.skill_service import SkillService

    class _FakeSkill:
        def to_dict_for_prompt(self, lightweight: bool = True) -> dict:
            return {"name": "pdf", "description": "PDF skill"}

    async def _fake_visible(self) -> list:
        return [_FakeSkill()]

    monkeypatch.setattr(SkillService, "_get_visible_skills", _fake_visible)
    service = SkillService.__new__(SkillService)

    zh = await service.generate_skills_prompt()
    en = await service.generate_skills_prompt(language="en")

    assert zh.startswith("<skills_index>\n## 可用专业技能\n")
    assert "## Skills使用原则" in zh and "任务前置匹配" in zh
    assert en.startswith("<skills_index>\n## Available Skills\n")
    assert "## Skill usage principles" in en and "Match skills before planning" in en


def _iter_tool_schemas(cls):
    """递归收集 BaseTool 子类上 @tool 声明的 schema"""
    for _, member in inspect.getmembers(cls):
        schema = getattr(member, "_tool_schema", None)
        if schema:
            yield schema
    for sub in cls.__subclasses__():
        yield from _iter_tool_schemas(sub)


def test_tool_schema_english_catalog_is_complete() -> None:
    import app.domain.agents.tools.pack_registry  # noqa: F401  确保全部工具类已导入
    from app.domain.agents.tools.base import BaseTool
    from app.domain.agents.tools.schema_i18n import TOOL_SCHEMA_EN

    missing_tools = []
    missing_params = []
    for schema in _iter_tool_schemas(BaseTool):
        function = schema["function"]
        name = function["name"]
        override = TOOL_SCHEMA_EN.get(name)
        if override is None or not override.get("description"):
            missing_tools.append(name)
            continue
        params_en = override.get("parameters") or {}
        for key in function["parameters"]["properties"]:
            if not params_en.get(key):
                missing_params.append(f"{name}.{key}")

    assert not missing_tools, f"缺少英文工具描述: {missing_tools}"
    assert not missing_params, f"缺少英文参数描述: {missing_params}"


def test_get_tools_english_does_not_mutate_chinese_schema() -> None:
    import app.domain.agents.tools.pack_registry  # noqa: F401
    from app.domain.agents.tools.base import BaseTool
    from app.domain.agents.tools.shell import ShellTool

    schemas = list(_iter_tool_schemas(BaseTool))
    zh_schema = next(s for s in schemas if s["function"]["name"] == "shell_execute")
    zh_desc = zh_schema["function"]["description"]

    tool = ShellTool.__new__(ShellTool)
    tool._tools_cache = None
    tool._tools_cache_en = None
    tool._budget_tracker = None
    en_schema = next(
        s for s in tool.get_tools("en") if s["function"]["name"] == "shell_execute"
    )

    assert en_schema["function"]["description"].startswith("Run commands in the specified Shell session")
    assert zh_schema["function"]["description"] == zh_desc
    assert "执行命令" in zh_desc
