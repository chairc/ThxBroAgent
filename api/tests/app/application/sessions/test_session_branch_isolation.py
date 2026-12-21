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

"""会话分支上下文严格隔离测试。

覆盖会话中断后分叉创建、同源分支召回隔离、当前分支包含开关、
独立会话正常召回、血缘解析失败降级与多层派生家族边界。
"""
import asyncio
from typing import Any, Dict, Iterable, List, Optional
from unittest.mock import AsyncMock, Mock

import pytest

from app.application.sessions.fork.service import SessionForkService
from app.application.sessions.recall.service import SessionRecallService
from app.domain.memory.models.memory import Memory
from app.domain.sessions.models.event import ErrorEvent, MessageEvent
from app.domain.sessions.models.session import Session


def _hit(session_id: str, message: str, rank: float = 1.0) -> Dict[str, Any]:
    """构造仓储召回行"""
    return {
        "session_id": session_id,
        "title": f"title-{session_id}",
        "role": "assistant",
        "message": message,
        "created_at": None,
        "rank": rank,
    }


class _FakeSessionRepo:
    """按预置分支家族与召回语料模拟会话仓储"""

    def __init__(
            self,
            lineage: Dict[str, Iterable[str]],
            hits: List[Dict[str, Any]],
            *,
            fail_lineage: bool = False,
    ) -> None:
        self._lineage = {sid: set(ids) for sid, ids in lineage.items()}
        self._hits = hits
        self._fail_lineage = fail_lineage
        self.last_search_kwargs: Optional[Dict[str, Any]] = None

    async def get_branch_session_ids(
            self, session_id: str, user_id: Optional[str] = None,
    ) -> List[str]:
        if self._fail_lineage:
            raise RuntimeError("lineage unavailable")
        return sorted(self._lineage.get(session_id, {session_id}))

    async def search_events(
            self,
            user_id: str,
            query_tsquery: str,
            top_k: int = 5,
            exclude_session_id: Optional[str] = None,
            exclude_session_ids: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        self.last_search_kwargs = {
            "exclude_session_id": exclude_session_id,
            "exclude_session_ids": exclude_session_ids,
        }
        excluded = {sid for sid in (exclude_session_ids or []) if sid}
        if exclude_session_id:
            excluded.add(exclude_session_id)
        return [h for h in self._hits if h["session_id"] not in excluded][:top_k]


class _FakeUow:
    """单会话仓储的上下文管理器替身"""

    def __init__(self, repo: _FakeSessionRepo) -> None:
        self.session = repo

    async def __aenter__(self) -> "_FakeUow":
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> bool:
        return False


def _family_lineage(family: Iterable[str]) -> Dict[str, set]:
    members = set(family)
    return {sid: members for sid in members}


@pytest.mark.asyncio
async def test_recall_excludes_entire_branch_family() -> None:
    """同源源会话、兄弟分支、下游分叉与 Worker 派生会话均被隔离"""
    lineage = _family_lineage(["source", "fork_a", "fork_b", "fork_b_child", "worker_root", "worker_fork"])
    lineage["other_root"] = {"other_root"}
    lineage["other_fork"] = {"other_root", "other_fork"}
    ordered = [
        "fork_a", "fork_b", "source", "fork_b_child", "worker_root",
        "worker_fork", "other_root", "other_fork",
    ]
    repo = _FakeSessionRepo(lineage, [_hit(sid, f"msg-{sid}", len(ordered) - i) for i, sid in enumerate(ordered)])
    service = SessionRecallService(lambda: _FakeUow(repo))

    result = await service.recall("user", "weather", exclude_session_id="fork_b")

    assert [hit.session_id for hit in result] == ["other_root", "other_fork"]
    assert repo.last_search_kwargs is not None
    assert set(repo.last_search_kwargs["exclude_session_ids"] or []) == {
        "source", "fork_a", "fork_b", "fork_b_child", "worker_root", "worker_fork",
    }


@pytest.mark.asyncio
async def test_recall_with_current_session_excludes_family_by_default() -> None:
    """工具传入当前会话 ID 且 include_current=false 时当前与家族全部排除"""
    lineage = _family_lineage(["source", "fork_a", "fork_b"])
    lineage["independent"] = {"independent"}
    repo = _FakeSessionRepo(lineage, [
        _hit("fork_a", "其他分支后续回答"),
        _hit("fork_b", "当前分支消息"),
        _hit("source", "源会话消息"),
        _hit("independent", "独立会话消息"),
    ])
    service = SessionRecallService(lambda: _FakeUow(repo))

    result = await service.recall(
        "user", "weather", current_session_id="fork_b", include_current=False,
    )

    assert [hit.session_id for hit in result] == ["independent"]


@pytest.mark.asyncio
async def test_recall_include_current_only_allows_current_session() -> None:
    """include_current=true 仅放行当前会话自身，同分支其他会话仍隔离"""
    lineage = _family_lineage(["source", "fork_a", "fork_b"])
    lineage["independent"] = {"independent"}
    repo = _FakeSessionRepo(lineage, [
        _hit("fork_a", "兄弟分支内容"),
        _hit("fork_b", "当前分支消息"),
        _hit("source", "源会话内容"),
        _hit("independent", "独立会话消息"),
    ])
    service = SessionRecallService(lambda: _FakeUow(repo))

    result = await service.recall(
        "user", "weather", current_session_id="fork_b", include_current=True,
    )

    assert [hit.session_id for hit in result] == ["fork_b", "independent"]
    assert repo.last_search_kwargs is not None
    assert set(repo.last_search_kwargs["exclude_session_ids"] or []) == {"source", "fork_a"}


@pytest.mark.asyncio
async def test_recall_independent_sessions_remain_connected() -> None:
    """无血缘关系的独立会话跨会话召回保持原有能力"""
    family_a = ["source", "fork_a", "fork_b"]
    family_b = ["other_root", "other_fork"]
    lineage = {**_family_lineage(family_a), **_family_lineage(family_b)}
    repo = _FakeSessionRepo(lineage, [
        _hit("fork_a", "独立对话A的历史内容"),
        _hit("other_root", "当前会话"),
        _hit("other_fork", "当前分支姊妹内容"),
        _hit("fork_b", "独立对话A的另一分支"),
    ])
    service = SessionRecallService(lambda: _FakeUow(repo))

    result = await service.recall(
        "user", "history", current_session_id="other_root", include_current=False,
    )

    assert [hit.session_id for hit in result] == ["fork_a", "fork_b"]


@pytest.mark.asyncio
async def test_recall_without_anchor_preserves_legacy_behavior() -> None:
    """未提供当前/排除会话 ID 时不做家族排除，保持旧调用兼容"""
    repo = _FakeSessionRepo({}, [_hit("s1", "一"), _hit("s2", "二")])
    service = SessionRecallService(lambda: _FakeUow(repo))

    result = await service.recall("user", "history")

    assert [hit.session_id for hit in result] == ["s1", "s2"]


@pytest.mark.asyncio
async def test_recall_fails_closed_when_lineage_unavailable() -> None:
    """分支血缘解析失败时返回空结果，不放行潜在跨分支内容"""
    repo = _FakeSessionRepo(
        {}, [_hit("fork_a", "兄弟分支内容"), _hit("fork_b", "当前分支内容")],
        fail_lineage=True,
    )
    service = SessionRecallService(lambda: _FakeUow(repo))

    result = await service.recall("user", "history", current_session_id="fork_b")

    assert result == []
    assert repo.last_search_kwargs is None


@pytest.mark.asyncio
async def test_interrupted_fork_isolates_prefix_events_and_memories() -> None:
    """错误锚点分叉只继承前缀事件与对应记忆，不携带锚点后的其他分支内容"""
    uow = AsyncMock()
    uow.__aenter__.return_value = uow
    uow.session.count_active_by_user.return_value = 0
    greeting = MessageEvent(role="user", message="hi")
    failure = ErrorEvent(error="No credit quota is available.")
    later_question = MessageEvent(role="user", message="济南 明天天气")
    later_answer = MessageEvent(role="assistant", message="济南明天多云", is_final=True)
    source = Session(
        id="source",
        user_id="user",
        title="新对话",
        events=[greeting, failure, later_question, later_answer],
        memories={"react": Memory(messages=[
            {"role": "user", "content": "济南 明天天气"},
            {"role": "assistant", "content": "济南明天多云"},
        ])},
    )
    uow.session.get_by_id.return_value = source
    service = SessionForkService(Mock(return_value=uow))
    service._run_fork_chat = AsyncMock()

    forked = await service.fork_session(
        "user", "source", failure.id, resume_message="继续",
    )
    await asyncio.sleep(0)

    assert forked.id != source.id
    assert forked.forked_from_session_id == "source"
    assert forked.fork_anchor_event_id == failure.id
    assert forked.events == [greeting]
    assert forked.memories["react"].messages == [{"role": "user", "content": "hi"}]
    service._run_fork_chat.assert_awaited_once_with(forked.id, "继续")
