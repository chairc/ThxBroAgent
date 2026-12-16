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

"""执行历史触发来源过滤回归测试"""
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.infrastructure.persistence.automation.repositories.db_task_execution_repository import (
    DBTaskExecutionRepository,
)


@pytest.mark.asyncio
@pytest.mark.parametrize("trigger", ["automatic", "manual", "schedule", "webhook", "mcp_event"])
async def test_filter_matches_display_for_count_and_items(trigger: str) -> None:
    """自动覆盖所有非手动记录，原有单项筛选仍精确匹配"""
    session = AsyncMock()
    session.execute.return_value = MagicMock()
    await DBTaskExecutionRepository(session).get_by_user_paginated("u", 0, 20, trigger_type=trigger)
    assert session.execute.await_count == 2
    for call in session.execute.await_args_list:
        query = str(call.args[0].compile(compile_kwargs={"literal_binds": True}))
        if trigger == "automatic":
            assert "trigger_type != 'manual'" in query
        else:
            assert f"trigger_type = '{trigger}'" in query
