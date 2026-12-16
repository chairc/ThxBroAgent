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

"""验证同一会话的受理、排队与只读重连"""

import asyncio
from contextlib import asynccontextmanager
from types import SimpleNamespace
from typing import AsyncIterator
from unittest.mock import AsyncMock, Mock

import pytest

from app.application.agents.chat import pipeline
from app.application.agents.runtime.coordination import SessionCoordinationMixin
from app.application.agents.runtime.shared import RuntimeStateMixin
from app.domain.sessions.models.event import BaseEvent, DoneEvent
from app.domain.sessions.models.session import Session, SessionStatus
from app.domain.sessions.models.session_queue import QueueDispatchConflict


class _Host(pipeline.ChatPipelineMixin, SessionCoordinationMixin, RuntimeStateMixin):
    def __init__(self) -> None:
        self._session_locks = {}
        self._locks_guard = asyncio.Lock()
        self._redis_lock = None
        self._queued_execution = SimpleNamespace(
            enqueue=AsyncMock(return_value=SimpleNamespace(
                item=SimpleNamespace(id="item"), position=2, pending=2,
            )),
            kick=Mock(), has_pending=AsyncMock(return_value=False),
        )
        self._session_turn_model = {"s": "first"}
        self._session_client_origin = {"s": "web"}
        self._session_selected_skill_ids = {"s": ["one"]}
        self.save_local_prefs = AsyncMock()
        self._resolve_group_turn_override = AsyncMock()
        self._get_task = AsyncMock(return_value=SimpleNamespace(done=False))
        self._safe_update_unread_count = AsyncMock()
        self.repo = AsyncMock()
        self.repo.get_by_id.return_value = Session(id="s", user_id="u", status=SessionStatus.RUNNING)

    @asynccontextmanager
    async def _uow_factory(self) -> AsyncIterator[SimpleNamespace]:
        yield SimpleNamespace(session=self.repo)

    async def _consume_output_stream(self, *args: object, **kwargs: object) -> AsyncIterator[BaseEvent]:
        yield DoneEvent()

    def _decorate_bot_identity(self, session_id: str, event: BaseEvent) -> BaseEvent:
        return event

    async def submit(self) -> BaseEvent:
        """提交新消息并等待独立的解锁任务调度"""
        events = [event async for event in self.chat(
            "s", "next", model_id="second", client_origin="desktop", skill_ids=["two"],
            enqueue_on_busy=True,
        )]
        await asyncio.sleep(0)
        assert len(events) == 1
        return events[0]


@pytest.fixture
def host(monkeypatch: pytest.MonkeyPatch) -> _Host:
    """隔离会话和外部依赖"""
    monkeypatch.setattr(pipeline, "resolve_session_working_language", AsyncMock(return_value="en"))
    return _Host()


@pytest.mark.asyncio
@pytest.mark.parametrize("locked", [True, False])
async def test_busy_rejects_without_overwriting_scope(host: _Host, monkeypatch: pytest.MonkeyPatch, locked: bool) -> None:
    monkeypatch.setenv("QUEUED_EXECUTION_ENABLED", "off")
    if locked:
        await host._try_lock_session("s")
    event = await host.submit()
    assert event.error_code == "SESSION_BUSY"
    assert host._session_turn_model["s"] == "first"
    assert host._session_selected_skill_ids["s"] == ["one"]
    assert host._session_client_origin["s"] == "web"
    host.save_local_prefs.assert_not_called()
    host._queued_execution.enqueue.assert_not_called()
    assert host._session_locks["s"].locked() is locked


@pytest.mark.asyncio
@pytest.mark.parametrize("reason", ["locked", "pending", "alive"])
async def test_queued_payload_and_lock(host: _Host, monkeypatch: pytest.MonkeyPatch, reason: str) -> None:
    monkeypatch.setenv("QUEUED_EXECUTION_ENABLED", "on")
    if reason == "locked":
        await host._try_lock_session("s")
    host._queued_execution.has_pending.return_value = reason == "pending"
    assert (await host.submit()).type == "queued"
    payload = host._queued_execution.enqueue.await_args.args[2]
    assert (payload.model_id, payload.skill_ids, payload.client_origin) == ("second", ["two"], "desktop")
    assert host._session_locks["s"].locked() is (reason == "locked")
    host.save_local_prefs.assert_not_called()


@pytest.mark.asyncio
async def test_reconnect_does_not_take_lock_or_enqueue(host: _Host) -> None:
    await host._try_lock_session("s")
    assert [e.type async for e in host.chat("s", latest_event_id="1-0")] == ["done"]
    assert host._session_locks["s"].locked()
    host.save_local_prefs.assert_not_called()
    host._queued_execution.enqueue.assert_not_called()


@pytest.mark.asyncio
async def test_dispatch_timeout_preserves_owner(host: _Host) -> None:
    await host._try_lock_session("s")
    assert not await asyncio.wait_for(host.acquire_dispatch_lock("s", timeout=0.01), 0.3)
    assert host._session_locks["s"].locked()


@pytest.mark.asyncio
async def test_dispatch_conflict_keeps_existing_task(host: _Host) -> None:
    with pytest.raises(QueueDispatchConflict):
        await anext(host.chat("s", "next", internal_queue_item_id="item"))
    host.repo.add_event.assert_not_called()
    host.save_local_prefs.assert_not_called()
