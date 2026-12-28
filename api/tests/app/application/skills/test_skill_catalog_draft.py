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

"""技能中心对话提炼（SkillDraftMixin）拆分后的特征测试。

覆盖回答不足拒绝、LLM 不可用降级模板、同名冲突告警、
LLM 判定不可提炼报错与草稿字段归一化。
"""
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.application.skills.service import SkillCatalogService
from app.domain.skills.models.skill_catalog import SkillRecord


class _SessionRepo:
    def __init__(self, session):
        self._session = session

    async def get_by_id(self, session_id):
        return self._session


class _FakeUow:
    def __init__(self, catalog, session=None):
        self.skill_catalog = catalog
        self.session = _SessionRepo(session)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False


class _FakeLLM:
    def __init__(self, content):
        self.content = content

    async def invoke(self, **kwargs):
        return {"content": self.content}


def _session(answer="这是一个足够长的回答内容，用于提炼可复用技能步骤，包含完整操作流程说明与注意事项，长度超过四十字符。"):
    events = [
        SimpleNamespace(type="message", role="user", message="怎么做？", id="u1", is_thinking=False, is_heartbeat=False),
        SimpleNamespace(type="message", role="assistant", message=answer, id="a1", is_thinking=False, is_heartbeat=False),
    ]
    return SimpleNamespace(user_id="u1", title="演示会话", events=events, latest_message=answer)


def _build(monkeypatch, llm_chain=None, existing=None, session=None):
    catalog = AsyncMock()
    catalog.get_by_name.return_value = existing
    session = session or _session()
    llm_chain = llm_chain or []
    service = SkillCatalogService(
        lambda: _FakeUow(catalog, session),
        llm=llm_chain[0] if llm_chain else None,
        fallback_llms=llm_chain[1:],
    )
    return service, catalog


@pytest.mark.asyncio
async def test_extract_draft_rejects_short_answer(monkeypatch):
    """回答内容不足 40 字时直接拒绝提炼，不调用 LLM"""
    service, _catalog = _build(monkeypatch, session=_session(answer="太短"))

    with pytest.raises(ValueError, match="该回答内容不足"):
        await service.extract_draft("u1", "s1")


@pytest.mark.asyncio
async def test_extract_draft_falls_back_to_template_and_warns_conflict(monkeypatch):
    """LLM 档位为空时降级原文模板草稿，并对同名个人技能给出冲突告警"""
    existing = SkillRecord(id="s-existing", name="whatever", owner_user_id="u1")
    service, catalog = _build(monkeypatch, existing=existing)

    draft = await service.extract_draft("u1", "s1")

    assert draft["name"].startswith("conv-skill-")
    assert draft["source_type"] == "conversation_summary"
    assert draft["source_session_id"] == "s1"
    assert draft["source_message_id"] == "a1"
    assert draft["content"].startswith("# 演示会话")
    assert any("AI 提炼暂不可用" in w for w in draft["warnings"])
    assert any("同名技能" in w for w in draft["warnings"])
    catalog.get_by_name.assert_awaited_once()


@pytest.mark.asyncio
async def test_extract_draft_raises_when_llm_reports_insufficient(monkeypatch):
    """LLM 判定回答不可提炼时转换为用户可读错误"""
    llm = _FakeLLM('{"insufficient": true, "reason": "缺少可复用步骤"}')
    service, _catalog = _build(monkeypatch, llm_chain=[llm])

    with pytest.raises(ValueError, match="该回答缺少可复用的操作步骤，暂无法提炼为技能"):
        await service.extract_draft("u1", "s1")


@pytest.mark.asyncio
async def test_extract_draft_normalizes_llm_payload(monkeypatch):
    """LLM 返回合法 JSON 时归一技能名/描述/正文并附 AI 草稿告警"""
    long_body = "步骤一：打开页面\n" + "细节" * 30
    payload = json.dumps(
        {"name": "My Demo Skill!", "description": "  演示  描述  ", "content": long_body},
        ensure_ascii=False,
    )
    service, _catalog = _build(monkeypatch, llm_chain=[_FakeLLM(payload)])

    draft = await service.extract_draft("u1", "s1")

    assert draft["name"] == "my-demo-skill"
    assert draft["description"] == "演示 描述"
    assert draft["content"] == long_body
    assert any("草稿由 AI" in w for w in draft["warnings"])
