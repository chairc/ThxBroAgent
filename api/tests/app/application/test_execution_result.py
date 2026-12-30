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


@pytest.mark.asyncio
async def test_executor_resolves_agent_service_lazily() -> None:
    """未配置模型时执行器仍可构建, 仅执行对话时才解析AgentService并缓存"""
    async def stream(**kwargs: object) -> AsyncIterator[BaseEvent]:
        yield DoneEvent()

    factory = MagicMock()
    uow = factory.return_value.__aenter__.return_value
    uow.task_execution = AsyncMock()
    uow.scheduled_task = AsyncMock()
    service = AsyncMock()
    agent = AsyncMock()
    agent.chat = stream
    provider = AsyncMock(return_value=agent)
    executor = TaskExecutor(
        factory, service, None, AutomationConfig(),
        agent_service_provider=provider,
    )
    run = TaskExecution(task_id="t", task_type=TaskType.SCHEDULED, user_id="u", session_id="s")
    await executor._run_execution(run)
    assert run.status.value == "success"
    provider.assert_awaited_once()
    assert await executor._resolve_agent_service() is agent
    provider.assert_awaited_once()
