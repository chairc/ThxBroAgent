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

"""四个 Agent 工具以端口 Protocol 消费服务时的行为回归测试。

服务以鸭子类型替身注入，验证端口替换应用层类型后工具主路径与降级路径不变。
"""
from types import SimpleNamespace
from typing import Any

import pytest

from app.domain.agents.tools.knowledge import KnowledgeTool
from app.domain.agents.tools.session_recall import SessionRecallTool
from app.domain.agents.tools.skill_authoring import SkillAuthoringTool
from app.domain.agents.tools.user_memory import UserMemoryTool


class _FakeKnowledgeRetriever:
    """知识库检索端口替身"""

    async def get_capability_hint(self, user_id: str, kb_ids=None) -> str:
        return f"hint:{user_id}"

    async def list_knowledge_bases(self, user_id: str):
        return [SimpleNamespace(id="kb1", name="库一", description="", enabled=True)]

    async def search(self, user_id: str, query: str, **kwargs: Any):
        return SimpleNamespace(hits=[])


class _FakeSessionRecaller:
    """跨会话召回端口替身"""

    async def recall(self, user_id: str, query: str, **kwargs: Any):
        return [SimpleNamespace(
            session_id="s2", title="旧会话", role="user",
            message="历史内容", created_at=None, rank=0.9,
        )]


class _FakeSkillCatalog:
    """技能目录端口替身"""

    async def build_skill_index(self, user_id: str) -> str:
        return f"index:{user_id}"

    async def save_skill(self, **kwargs: Any):
        return True, "技能已保存"


class _FakeUserMemoryStore:
    """用户记忆端口替身"""

    async def get_snapshot(self, user_id: str, **kwargs: Any) -> str:
        return f"snapshot:{user_id}"

    async def save(self, **kwargs: Any):
        return True, "记忆已保存"

    async def search(self, user_id: str, query: str, **kwargs: Any):
        return []


@pytest.mark.asyncio
async def test_knowledge_tool_consumes_port() -> None:
    """知识库工具经端口取库列表；服务缺失时返回引导错误"""
    tool = KnowledgeTool(knowledge_service=_FakeKnowledgeRetriever(), user_id="u1")

    result = await tool.list_knowledge_bases()
    assert result.success is True
    assert result.data[0]["id"] == "kb1"

    degraded = await KnowledgeTool().list_knowledge_bases()
    assert degraded.success is False


@pytest.mark.asyncio
async def test_session_recall_tool_consumes_port() -> None:
    """召回工具经端口检索；服务缺失时返回引导错误"""
    tool = SessionRecallTool(
        recall_service=_FakeSessionRecaller(),
        user_id="u1",
        current_session_id="s1",
    )

    result = await tool.search_sessions(query="历史")
    assert result.success is True
    assert result.data["hits"][0]["session_id"] == "s2"

    degraded = await SessionRecallTool().search_sessions(query="历史")
    assert degraded.success is False


@pytest.mark.asyncio
async def test_session_recall_tool_forwards_branch_isolation_params() -> None:
    """工具始终透传当前会话 ID 与 include_current，供服务端做分支家族隔离"""
    calls: list[dict[str, Any]] = []

    class _RecordingRecaller:
        async def recall(self, user_id: str, query: str, **kwargs: Any):
            calls.append({"user_id": user_id, "query": query, **kwargs})
            return []

    tool = SessionRecallTool(
        recall_service=_RecordingRecaller(),
        user_id="u1",
        current_session_id="fork_b",
    )

    await tool.search_sessions(query="历史")
    await tool.search_sessions(query="历史", include_current=True)

    assert calls[0]["current_session_id"] == "fork_b"
    assert calls[0]["include_current"] is False
    assert calls[0]["exclude_session_id"] == "fork_b"
    assert calls[1]["current_session_id"] == "fork_b"
    assert calls[1]["include_current"] is True
    assert calls[1]["exclude_session_id"] is None


@pytest.mark.asyncio
async def test_skill_authoring_tool_consumes_port() -> None:
    """技能工具经端口保存；服务缺失时返回引导错误"""
    tool = SkillAuthoringTool(skill_service=_FakeSkillCatalog(), user_id="u1")

    result = await tool.skill_save("skill-a", "描述", "正文")
    assert result.success is True
    assert await tool.get_skill_index() == "index:u1"

    degraded = await SkillAuthoringTool().skill_save("skill-a", "描述", "正文")
    assert degraded.success is False


@pytest.mark.asyncio
async def test_user_memory_tool_consumes_port() -> None:
    """记忆工具经端口写入；服务缺失时返回引导错误"""
    tool = UserMemoryTool(memory_service=_FakeUserMemoryStore(), user_id="u1")

    result = await tool.memory_save("用户偏好中文")
    assert result.success is True
    assert await tool.get_memory_snapshot() == "snapshot:u1"

    degraded = await UserMemoryTool().memory_save("用户偏好中文")
    assert degraded.success is False
