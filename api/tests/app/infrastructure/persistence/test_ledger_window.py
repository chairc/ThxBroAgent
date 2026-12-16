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

"""账本活跃会话与近期历史的查询边界测试"""
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import create_engine

from app.infrastructure.persistence.sessions.repositories.session_ledger_repository import SessionLedgerRepositoryMixin


@pytest.mark.asyncio
@pytest.mark.parametrize(("completed", "limit"), [(32, 32), (75, 60), (75, 2)])
async def test_active_survives_history_limit(completed: int, limit: int) -> None:
    """在隔离数据库实际执行投影查询，历史不能挤掉更早的活跃会话"""
    repo = SessionLedgerRepositoryMixin()
    repo.db_session = AsyncMock()
    engine = create_engine("sqlite://")
    with engine.connect() as connection:
        connection.connection.driver_connection.create_function("jsonb_array_length", 1, len)
        connection.exec_driver_sql("""CREATE TABLE sessions (
            id TEXT, user_id TEXT, parent_session_id TEXT, title TEXT, status TEXT,
            latest_message TEXT DEFAULT 'msg', latest_message_at DATETIME, updated_at DATETIME,
            wait_reason TEXT, failure_summary TEXT, project_id TEXT, bot_id TEXT,
            automation_task_id TEXT, forked_from_session_id TEXT, unread_message_count INT,
            files TEXT DEFAULT ''
        )""")
        connection.exec_driver_sql(
            "INSERT INTO sessions (id, user_id, status, latest_message_at) VALUES (?, 'u', 'completed', '2026-03-01')",
            [(str(i),) for i in range(completed)],
        )
        connection.exec_driver_sql("""INSERT INTO sessions (id, user_id, parent_session_id, status) VALUES
            ('old', 'u', NULL, 'waiting'), ('other', 'v', NULL, 'running'), ('child', 'u', 'old', 'pending')""")
        repo.db_session.execute.side_effect = connection.execute
        rows = await repo.get_ledger_rows("u", limit)
    assert len(rows) == limit + 1
    assert rows[-1]["session_id"] == "old"
    assert all(row["status"] == "completed" for row in rows[:-1])
