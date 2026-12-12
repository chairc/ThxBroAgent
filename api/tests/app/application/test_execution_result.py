"""自动执行轮次结果和租约收尾回归测试"""
import asyncio
from typing import AsyncIterator
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.application.automation.scheduling.executor import TaskExecutor
from app.domain.app_config.models.app_config import AutomationConfig
from app.domain.automation.models.automation import TaskExecution, TaskType
from app.domain.sessions.models.event import BaseEvent, DoneEvent, ErrorEvent, MessageEvent, WaitEvent


@pytest.mark.asyncio
@pytest.mark.parametrize(("events", "result"), [
    ([WaitEvent(reason="confirm")], "waiting"),
    ([WaitEvent(async_handles=[{"task_id": "x"}]), DoneEvent()], "waiting"),
    ([DoneEvent()], "success"),
    ([MessageEvent(is_final=True)], "success"),
    ([MessageEvent()], "failed"),
    ([], "failed"),
    ([ErrorEvent(error="error")], "failed"),
    ([asyncio.CancelledError()], "cancelled"),
])
async def test_execution_outcome(events: list, result: str) -> None:
    """等待结束自动轮次并释放租约，失败、取消、完成各只收尾一次"""
    async def stream(**kwargs: object) -> AsyncIterator[BaseEvent]:
        for event in events:
            if isinstance(event, BaseException):
                raise event
            yield event

    factory = MagicMock()
    uow = factory.return_value.__aenter__.return_value
    uow.task_execution = AsyncMock()
    uow.scheduled_task = AsyncMock()
    service = AsyncMock()
    agent = AsyncMock()
    agent.chat = stream
    executor = TaskExecutor(factory, service, agent, AutomationConfig())
    run = TaskExecution(task_id="t", task_type=TaskType.SCHEDULED, user_id="u", session_id="s")
    if result == "cancelled":
        with pytest.raises(asyncio.CancelledError):
            await executor._run_execution(run)
        result = "failed"
    else:
        await executor._run_execution(run)
    finalize = uow.task_execution.finalize_running
    finalize.assert_awaited_once()
    assert finalize.await_args.kwargs["status"] == result == run.status.value
    assert run.lease_expires_at is None
    if result != "failed":
        agent.stop_session.assert_not_awaited()
        service.increment_unread.assert_awaited_once_with("s")
