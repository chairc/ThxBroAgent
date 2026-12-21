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

"""ChatEventStreamMixin 续传游标兜底测试。

验证空流/断线重连传入的 latest_event_id 仅在合法 Redis Stream ID 时透传,
UUID(DB 事件 id)或空值回退 '0-0' 从任务输出流头部读取, 防止队列层回退 '$'
跳过已入队事件(如最终答案)。
"""

import asyncio
from typing import Any, List, Tuple

import pytest

from app.application.agents.chat.stream import ChatEventStreamMixin
from app.domain.sessions.models.event import BaseEvent, DoneEvent


class _FakeOutputQueue:
    """记录 start_id 的假输出队列, 首条返回 DoneEvent 结束消费循环"""

    def __init__(self) -> None:
        self.start_ids: List[Any] = []
        self._events: List[Tuple[str, str]] = [
            ("1734390000000-0", DoneEvent().model_dump_json()),
        ]

    async def get(self, start_id: str = None, block_ms: int = None) -> Tuple[str, Any]:
        self.start_ids.append(start_id)
        if not self._events:
            return None, None
        return self._events.pop(0)

    async def is_empty(self) -> bool:
        return not self._events


class _FakeTask:
    """仅提供输出流消费循环所需字段的任务替身"""

    def __init__(self) -> None:
        self.id = "task-1"
        self.done = True
        self.output_stream = _FakeOutputQueue()


class _Host(ChatEventStreamMixin):
    """隔离后台调度依赖的 mixin 宿主"""

    async def _safe_complete_session(self, session_id: str) -> None:
        return None

    async def _schedule_sandbox_ttl(self, session_id: str) -> None:
        return None

    async def _notify_desktop_session_end(
        self, session_id: str, user_id: str, is_error: bool = False,
    ) -> None:
        return None

    async def _mark_skill_usage_outcome(self, session_id: str, done: bool = True) -> None:
        return None


async def _collect_start_ids(latest_event_id: Any) -> List[Any]:
    task = _FakeTask()
    host = _Host()
    events = [ev async for ev in host._consume_output_stream("s1", task, latest_event_id)]
    assert len(events) == 1 and isinstance(events[0], DoneEvent)
    # 让 DoneEvent 分支调度的后台任务执行完毕, 避免测试结束遗留 pending task
    await asyncio.sleep(0)
    return task.output_stream.start_ids


@pytest.mark.asyncio
@pytest.mark.parametrize("cursor", ["550e8400-e29b-41d4-a716-446655440000", None, ""])
async def test_invalid_or_empty_cursor_replays_from_stream_head(cursor: Any) -> None:
    assert await _collect_start_ids(cursor) == ["0-0"]


@pytest.mark.asyncio
async def test_valid_stream_id_cursor_is_preserved() -> None:
    assert await _collect_start_ids("1734390000000-0") == ["1734390000000-0"]
