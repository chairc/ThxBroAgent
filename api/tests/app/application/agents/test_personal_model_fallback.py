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

"""仅个人模型场景的任务装配测试。

验证平台档位缺失时分类/检索重排回落本轮个人模型，以及无任何可用模型时
在任务创建阶段以 46001 业务错误显式拒绝。
"""
from types import SimpleNamespace

import pytest

from app.application.agents.context.tools import AgentToolAssemblyMixin
from app.application.agents.task import factory as factory_module
from app.application.agents.task.factory import TaskFactoryMixin
from app.application.errors.exceptions import ModelNotConfiguredError
from app.domain.sessions.models.event import MessageEvent
from app.domain.sessions.models.session import SessionStatus


class _MinimalHost(TaskFactoryMixin):
    """承载任务工厂 mixin 的最小宿主"""


class _ToolHost(AgentToolAssemblyMixin):
    """承载工具装配 mixin 的最小宿主"""


def test_retrieval_semantics_uses_turn_model_when_platform_tiers_missing():
    host = _ToolHost.__new__(_ToolHost)
    host._fast_llm = None
    host._planner_llm = None
    host._llm = None
    host._json_parser = object()
    host._agent_config = SimpleNamespace(
        retrieval_rerank_enabled=True,
        query_expansion_groups=None,
    )
    personal_llm = object()

    reranker, expansion_groups = host._build_retrieval_semantics(fallback_llm=personal_llm)

    assert reranker is not None
    assert reranker._llm is personal_llm
    assert expansion_groups is None


def test_retrieval_semantics_skips_reranker_without_any_llm():
    host = _ToolHost.__new__(_ToolHost)
    host._fast_llm = None
    host._planner_llm = None
    host._llm = None
    host._json_parser = object()
    host._agent_config = SimpleNamespace(
        retrieval_rerank_enabled=True,
        query_expansion_groups=None,
    )

    reranker, _ = host._build_retrieval_semantics()

    assert reranker is None


@pytest.mark.asyncio
async def test_direct_reply_classification_falls_back_to_turn_model(monkeypatch):
    captured = {}

    async def _fake_classify(text, llm=None, has_attachments=False):
        captured["llm"] = llm
        return "complex"

    monkeypatch.setattr(factory_module, "classify_query_with_llm", _fake_classify)
    host = _MinimalHost.__new__(_MinimalHost)
    host._fast_llm = None
    host._planner_llm = None
    host._llm = None
    host._session_selected_skill_ids = {}
    personal_llm = object()
    session = SimpleNamespace(id="s1", status=SessionStatus.PENDING)
    message_event = MessageEvent(role="user", message="hello")

    result = await host._create_direct_reply_task(
        session, message_event, None, turn_model=SimpleNamespace(llm=personal_llm),
    )

    assert result is None
    assert captured["llm"] is personal_llm


@pytest.mark.asyncio
async def test_create_task_rejects_when_no_model_configured():
    class _NoModelHost(TaskFactoryMixin):
        def __init__(self) -> None:
            self._llm = None
            self._credit_service = None

        async def _resolve_bot_profile(self, session):
            return None

        async def _load_user_style_block(self, session, message_event):
            return ""

        async def _consume_turn_model(self, session, bot_profile):
            return None

    host = _NoModelHost()
    session = SimpleNamespace(id="s1", user_id="u1")

    with pytest.raises(ModelNotConfiguredError) as exc:
        await host._create_task(session, None)

    assert exc.value.code == 46001
