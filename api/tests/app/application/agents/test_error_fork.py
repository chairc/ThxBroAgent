"""验证从错误事件分叉时保留首轮任务要求"""

import asyncio
from unittest.mock import AsyncMock, Mock

import pytest

from app.application.sessions.fork.service import SessionForkService
from app.domain.sessions.models.event import ErrorEvent, MessageEvent
from app.domain.sessions.models.session import Session


@pytest.mark.asyncio
async def test_resume_before_first_memory_write() -> None:
    uow = AsyncMock()
    uow.__aenter__.return_value = uow
    uow.session.count_active_by_user.return_value = 0
    question = MessageEvent(role="user", message="group by category")
    failure = ErrorEvent(error="interrupted")
    uow.session.get_by_id.return_value = Session(
        id="source", user_id="user", events=[question, failure, MessageEvent(role="user", message="later")],
    )
    service = SessionForkService(Mock(return_value=uow))
    service._run_fork_chat = AsyncMock()
    forked = await service.fork_session("user", "source", failure.id, resume_message="continue")
    await asyncio.sleep(0)
    assert forked.events == [question]
    service._run_fork_chat.assert_awaited_once_with(forked.id, "group by category\n\ncontinue")
