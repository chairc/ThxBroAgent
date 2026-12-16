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

"""任务异常转为错误事件后仍应准确结算"""

from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from app.application.app_config.usage.turn_usage_accumulator import TurnUsageAccumulator
from app.domain.agents.runtime.agent_task_runner import AgentTaskRunner
from app.domain.app_config.models.llm_model import ModelCallStatus, ModelScope
from app.domain.sessions.models.event import ErrorEvent


class _Runner(AgentTaskRunner):
    _lifecycle = None
    _bootstrap = None


@pytest.mark.asyncio
@pytest.mark.parametrize("usage", [True, False])
async def test_handled_error_is_audited_once(usage: bool) -> None:
    svc = AsyncMock()
    model = SimpleNamespace(model_id="m", model_name="demo", scope=ModelScope.OFFICIAL)
    accumulator = TurnUsageAccumulator(svc, "u", model, "s")
    runner = _Runner.__new__(_Runner)
    runner._turn_usage_accumulator = accumulator
    runner._lifecycle = AsyncMock()
    runner._lifecycle.bind_shell_progress_publisher = Mock()
    runner._session_id = "s"
    runner._shell_console_sent_count = {}
    runner._bootstrap = AsyncMock()
    runner._pop_event = AsyncMock(side_effect=RuntimeError("input failed"))
    runner._put_and_add_event = AsyncMock()
    runner._emit_degraded_summary = AsyncMock()
    runner._cleanup_tools = AsyncMock()
    runner._maybe_extract_memories = Mock()
    runner._uow_factory = Mock(return_value=AsyncMock())
    if usage:
        accumulator.record(SimpleNamespace(prompt_tokens=45, completion_tokens=6))
    await runner.invoke(SimpleNamespace(input_stream=SimpleNamespace(is_empty=AsyncMock(return_value=False))))
    assert isinstance(runner._put_and_add_event.await_args.args[-1], ErrorEvent)
    svc.record_audit.assert_awaited_once()
    audit = svc.record_audit.await_args.args[0]
    assert audit.status == ModelCallStatus.ERROR
    assert audit.error_code == "RuntimeError"
    assert svc.record.await_count == int(usage)
