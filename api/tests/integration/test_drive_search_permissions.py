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

"""文件库搜索的权限过滤集成测试（需真实 PostgreSQL）。

覆盖 `DBDriveRepository.search_entries` 的 SQL 行为：本人节点可见、
直接共享的文件可见、共享文件夹的后代继承可见、未共享与他人的节点不可见，
且正文 FTS 分支同样受权限约束。所有数据在测试结束时回滚，不污染数据库。

运行方式见同目录 README.md。
"""
import os
import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from app.infrastructure.persistence.base import Base
from app.infrastructure.persistence.drive.models.drive import (
    DriveContentModel,
    DriveEntryModel,
    DriveShareLinkModel,
    DriveShareModel,
)
from app.infrastructure.persistence.drive.repositories.db_drive_repository import DBDriveRepository
from app.infrastructure.persistence.files.models.file import FileModel

_URL_ENV = "TEST_POSTGRES_URL"


def _dsn() -> str:
    """读取集成测试数据库连接串"""
    dsn = os.getenv(_URL_ENV, "").strip()
    if not dsn:
        pytest.skip(f"未设置 {_URL_ENV}，跳过需要真实 PostgreSQL 的集成用例（见 README.md）")
    return dsn


async def _seed(session: AsyncSession, suffix: str) -> dict:
    """写入树、共享与正文索引，返回各节点 id"""
    ids = {
        "shared_folder": f"it-docs-{suffix}",
        "shared_file": f"it-report-{suffix}",
        "shared_secret": f"it-secret-{suffix}",
        "root_secret": f"it-root-secret-{suffix}",
        "other_user_file": f"it-other-{suffix}",
        "viewer_file": f"it-viewer-{suffix}",
    }
    session.add_all([
        DriveEntryModel(id=ids["shared_folder"], owner_id="it-owner", parent_id=None,
                        entry_type="folder", name=f"docs-{suffix}"),
        DriveEntryModel(id=ids["shared_file"], owner_id="it-owner", parent_id=ids["shared_folder"],
                        entry_type="file", name=f"报告-{suffix}.md", content_kind="markdown"),
        DriveEntryModel(id=ids["shared_secret"], owner_id="it-owner", parent_id=None,
                        entry_type="file", name=f"内部-{suffix}.md", content_kind="markdown"),
        DriveEntryModel(id=ids["root_secret"], owner_id="it-owner", parent_id=None,
                        entry_type="file", name=f"根目录机密-{suffix}.md", content_kind="markdown"),
        DriveEntryModel(id=ids["other_user_file"], owner_id="it-other-owner", parent_id=None,
                        entry_type="file", name=f"报告-他人-{suffix}.md", content_kind="markdown"),
        DriveEntryModel(id=ids["viewer_file"], owner_id="it-viewer", parent_id=None,
                        entry_type="file", name=f"我的报告-{suffix}.md", content_kind="markdown"),
        DriveShareModel(id=f"it-share-{suffix}", entry_id=ids["shared_folder"],
                        grantee_user_id="it-viewer", permission="viewer", created_by="it-owner"),
    ])
    await session.flush()

    # 正文字段用同一组词元建立 FTS 索引；查看者无权的正文同样写入，验证权限先于命中
    for entry_id in (
        ids["shared_file"], ids["shared_secret"], ids["root_secret"], ids["other_user_file"],
    ):
        session.add(DriveContentModel(entry_id=entry_id, text_content="季度预算说明", char_count=6))
    await session.flush()
    for entry_id, tokens in (
        (ids["shared_file"], "季度 预算"),
        (ids["shared_secret"], "季度 预算"),
        (ids["root_secret"], "季度 预算"),
        (ids["other_user_file"], "季度 预算"),
    ):
        await session.execute(
            text(
                "UPDATE drive_contents SET search_vector = to_tsvector('simple', :tokens)"
                " WHERE entry_id = :entry_id"
            ),
            {"tokens": tokens, "entry_id": entry_id},
        )
    return ids


@pytest.mark.asyncio
async def test_search_respects_owner_share_and_folder_inheritance():
    suffix = uuid.uuid4().hex[:8]
    engine = create_async_engine(_dsn(), poolclass=NullPool)
    tables = [
        FileModel.__table__,
        DriveEntryModel.__table__,
        DriveContentModel.__table__,
        DriveShareModel.__table__,
        DriveShareLinkModel.__table__,
    ]
    try:
        async with engine.begin() as conn:
            await conn.run_sync(lambda sync_conn: Base.metadata.create_all(sync_conn, tables=tables))

        async with engine.connect() as conn:
            session = AsyncSession(bind=conn)
            try:
                ids = await _seed(session, suffix)
                repo = DBDriveRepository(session)

                # 1) 名称命中：查看者可见本人 + 共享文件夹后代，不可见未共享的兄弟节点与他人节点
                by_name = await repo.search_entries("it-viewer", f"报告-{suffix}", "", 50)
                names = {entry.id for entry in by_name}
                assert ids["viewer_file"] in names
                assert ids["shared_file"] in names
                assert ids["shared_secret"] not in names
                assert ids["root_secret"] not in names
                assert ids["other_user_file"] not in names

                # 2) 正文 FTS 命中：权限过滤先于全文命中，未共享正文不返回
                by_fts = await repo.search_entries("it-viewer", "无名称命中", "季度 | 预算", 50)
                fts_ids = {entry.id for entry in by_fts}
                assert ids["shared_file"] in fts_ids
                assert ids["shared_secret"] not in fts_ids
                assert ids["root_secret"] not in fts_ids
                assert ids["other_user_file"] not in fts_ids

                # 3) 归属者可见自己的全部命中，但看不到他人节点
                owner_hits = await repo.search_entries("it-owner", "无名称命中", "季度 | 预算", 50)
                owner_ids = {entry.id for entry in owner_hits}
                assert {ids["shared_file"], ids["shared_secret"], ids["root_secret"]} <= owner_ids
                assert ids["other_user_file"] not in owner_ids
                assert ids["viewer_file"] not in owner_ids

                # 4) 分享撤销后立即失权（继承随共享行删除失效）
                await session.execute(
                    text("DELETE FROM drive_shares WHERE id = :share_id"),
                    {"share_id": f"it-share-{suffix}"},
                )
                await session.flush()
                after_revoke = await repo.search_entries("it-viewer", f"报告-{suffix}", "", 50)
                revoked_ids = {entry.id for entry in after_revoke}
                assert ids["shared_file"] not in revoked_ids
                assert ids["viewer_file"] in revoked_ids

                # 5) limit 生效
                limited = await repo.search_entries("it-owner", "无名称命中", "季度 | 预算", 1)
                assert len(limited) == 1
            finally:
                # 回滚种子数据，保持数据库干净
                await session.rollback()
                await session.close()
    finally:
        await engine.dispose()
