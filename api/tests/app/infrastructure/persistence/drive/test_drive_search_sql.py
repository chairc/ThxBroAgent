# -*- coding: utf-8 -*-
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

"""文件库搜索 SQL 的权限过滤结构测试（无需数据库）。

断言权限过滤发生在 SQL 层：查询条件必须同时包含“本人节点”与
“直接共享 + 后代继承的递归 CTE”，FTS 分支也必须复用同一权限条件。
"""
import pytest
from sqlalchemy.dialects import postgresql

from app.infrastructure.persistence.drive.repositories.db_drive_repository import DBDriveRepository


class _EmptyResult:
    """空结果集替身"""

    def scalars(self):
        return self

    def all(self):
        return []


class _CapturingSession:
    """记录仓储执行语句的会话替身"""

    def __init__(self) -> None:
        self.statements = []

    async def execute(self, stmt):
        self.statements.append(stmt)
        return _EmptyResult()


def _compile(stmt):
    """将语句编译为 PostgreSQL 方言 SQL 文本与绑定参数"""
    compiled = stmt.compile(dialect=postgresql.dialect())
    return str(compiled), compiled.params


async def _search_sql(query_text: str, query_tokens: str, limit: int = 20):
    """执行搜索并返回其编译后的 SQL 与参数"""
    session = _CapturingSession()
    repo = DBDriveRepository(session)
    await repo.search_entries("user-1", query_text, query_tokens, limit)
    assert len(session.statements) == 1
    return _compile(session.statements[0])


@pytest.mark.asyncio
async def test_search_sql_filters_by_owner_or_shared_tree():
    sql, params = await _search_sql("报告", "报告")

    # 权限过滤必须在 SQL 层：本人节点 OR 递归共享树
    assert "drive_entries.owner_id = " in sql
    assert "WITH RECURSIVE drive_shared_tree" in sql
    assert "drive_shares.grantee_user_id = " in sql
    # 递归段沿 parent_id 向下继承共享文件夹的后代
    assert "drive_entries.parent_id = drive_shared_tree.id" in sql
    assert "user-1" in params.values()


@pytest.mark.asyncio
async def test_search_sql_fts_branch_keeps_permission_filter():
    sql, params = await _search_sql("季度预算", "季度 | 预算")

    # 名称兜底与正文 FTS 任一命中
    assert "to_tsquery(" in sql
    assert "drive_contents.search_vector @@" in sql
    assert "ts_rank" in sql
    # FTS 分支同样带权限过滤，不允许只按正文命中绕过权限
    assert "drive_entries.owner_id = " in sql
    assert "WITH RECURSIVE drive_shared_tree" in sql
    assert "季度 | 预算" in params.values()


@pytest.mark.asyncio
async def test_search_sql_without_tokens_only_matches_name():
    sql, params = await _search_sql("报告", "", limit=5)

    assert "LIKE" in sql
    assert "to_tsquery" not in sql
    assert "LIMIT" in sql
    assert 5 in params.values()
