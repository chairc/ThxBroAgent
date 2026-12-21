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

"""会话分支家族血缘查询测试。

在隔离 SQLite 中验证递归 CTE 同时沿分叉边与 Worker 派生边求连通家族，
并遵守用户边界，不把独立会话或他用户会话混入结果。
"""
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import create_engine

from app.infrastructure.persistence.sessions.repositories.db_session_repository import (
    DBSessionRepository,
)


@pytest.mark.asyncio
async def test_branch_lineage_traverses_fork_and_worker_edges() -> None:
    """源会话、兄弟分叉、下游分叉与 Worker 子会话均属于同一分支家族"""
    repo = DBSessionRepository(AsyncMock())
    engine = create_engine("sqlite://")
    with engine.connect() as connection:
        connection.exec_driver_sql("""CREATE TABLE sessions (
            id TEXT PRIMARY KEY,
            user_id TEXT,
            forked_from_session_id TEXT,
            parent_session_id TEXT
        )""")
        connection.exec_driver_sql("""INSERT INTO sessions
            (id, user_id, forked_from_session_id, parent_session_id) VALUES
            ('source', 'u', NULL, NULL),
            ('fork_a', 'u', 'source', NULL),
            ('fork_b', 'u', 'source', NULL),
            ('fork_b_child', 'u', 'fork_b', NULL),
            ('worker_root', 'u', NULL, 'source'),
            ('worker_fork', 'u', NULL, 'fork_b'),
            ('independent', 'u', NULL, NULL),
            ('cross_user', 'v', 'source', NULL)
        """)
        repo.db_session.execute.side_effect = connection.execute
        ids = await repo.get_branch_session_ids("fork_b", user_id="u")

    assert ids == [
        "fork_a", "fork_b", "fork_b_child", "source", "worker_fork", "worker_root",
    ]
    assert "independent" not in ids
    assert "cross_user" not in ids


@pytest.mark.asyncio
async def test_branch_lineage_isolated_roots_and_multi_level_chain() -> None:
    """独立会话互不串入；三级分叉链从任意节点均可回溯全家族"""
    repo = DBSessionRepository(AsyncMock())
    engine = create_engine("sqlite://")
    with engine.connect() as connection:
        connection.exec_driver_sql("""CREATE TABLE sessions (
            id TEXT PRIMARY KEY,
            user_id TEXT,
            forked_from_session_id TEXT,
            parent_session_id TEXT
        )""")
        connection.exec_driver_sql("""INSERT INTO sessions
            (id, user_id, forked_from_session_id, parent_session_id) VALUES
            ('root', 'u', NULL, NULL),
            ('child', 'u', 'root', NULL),
            ('grandchild', 'u', 'child', NULL),
            ('sibling', 'u', 'root', NULL),
            ('other', 'u', NULL, NULL)
        """)
        repo.db_session.execute.side_effect = connection.execute
        chain_ids = await repo.get_branch_session_ids("grandchild", user_id="u")
        other_ids = await repo.get_branch_session_ids("other", user_id="u")

    assert chain_ids == ["child", "grandchild", "root", "sibling"]
    assert other_ids == ["other"]
