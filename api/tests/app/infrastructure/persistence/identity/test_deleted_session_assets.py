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

"""会话资源交接与注销清理的持久化回归"""

from unittest.mock import AsyncMock, Mock

import pytest
from sqlalchemy.dialects import postgresql

from app.infrastructure.persistence.identity.repositories.db_account_cleanup_repository import (
    DBAccountCleanupRepository,
)
from app.infrastructure.persistence.sessions.repositories.db_session_repository import DBSessionRepository


@pytest.mark.asyncio
async def test_session_deletion_retains_cleanup_ids_and_removes_events() -> None:
    db = AsyncMock()
    db.execute.return_value = Mock()
    db.execute.return_value.all.return_value = [("s", "u", [{"id": "f", "key": "private"}])]
    index = AsyncMock()
    await DBSessionRepository(db, index).delete_by_id("s")
    index.remember.assert_awaited_once_with("u", {"f"})
    assert "DELETE FROM session_events" in str(db.execute.await_args.args[0])


@pytest.mark.asyncio
async def test_deleted_ids_are_rechecked_against_live_references() -> None:
    db = AsyncMock()
    sessions, files = Mock(), Mock()
    sessions.scalars.return_value.all.return_value = []
    files.all.return_value = [("f", "key")]
    db.execute.side_effect = [sessions, files]
    result = await DBAccountCleanupRepository(db).collect_file_assets("u", {"f"})
    assert result == [("f", "key")]
    sql = str(db.execute.await_args.args[0].compile(dialect=postgresql.dialect()))
    for table in (
        "sessions", "session_events", "scheduled_tasks", "template_tasks", "task_executions",
        "session_message_queue",
    ):
        assert table in sql
    assert "EXISTS" in sql


@pytest.mark.asyncio
async def test_failed_claim_enters_cooldown() -> None:
    db = AsyncMock()
    await DBAccountCleanupRepository(db).release_claim("u")
    params = db.execute.await_args.args[0].compile().params
    assert params["deletion_cleanup_claimed_at"] is not None
