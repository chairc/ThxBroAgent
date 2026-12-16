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

"""文件库 ORM 映射、约束与领域转换单元测试。"""
from datetime import datetime, timedelta

from sqlalchemy.dialects.postgresql import TSVECTOR

from app.domain.drive.models.drive import (
    DriveContent,
    DriveEntry,
    DriveShare,
    DriveShareLink,
)
from app.infrastructure.persistence.drive.models.drive import (
    DriveContentModel,
    DriveEntryModel,
    DriveFavoriteModel,
    DriveQuotaModel,
    DriveShareLinkModel,
    DriveShareModel,
    DriveUsageModel,
)


def test_drive_entry_round_trip():
    entry = DriveEntry(
        owner_id="user-1",
        parent_id=None,
        entry_type="file",
        name="note.md",
        extension="md",
        mime_type="text/markdown",
        size_bytes=12,
        content_kind="markdown",
        content_hash="abc",
    )
    model = DriveEntryModel.from_domain(entry)
    model.created_at = entry.created_at
    model.updated_at = entry.updated_at
    restored = model.to_domain()

    assert restored.id == entry.id
    assert restored.owner_id == "user-1"
    assert restored.name == "note.md"
    assert restored.is_folder is False


def test_drive_entry_update_keeps_identity_fields():
    entry = DriveEntry(owner_id="user-1", name="old.md")
    model = DriveEntryModel.from_domain(entry)

    entry.owner_id = "user-2"
    entry.name = "new.md"
    model.update_from_domain(entry)

    assert model.owner_id == "user-1"
    assert model.name == "new.md"


def test_drive_entry_unique_indexes_declared():
    indexes = {index.name: index for index in DriveEntryModel.__table__.indexes}

    parent_index = indexes["ux_drive_entries_owner_parent_name"]
    root_index = indexes["ux_drive_entries_owner_root_name"]

    assert parent_index.unique is True
    assert root_index.unique is True
    assert "parent_id IS NOT NULL" in str(
        parent_index.dialect_options["postgresql"]["where"]
    )
    assert "parent_id IS NULL" in str(
        root_index.dialect_options["postgresql"]["where"]
    )


def test_drive_entry_foreign_keys_cascade():
    foreign_keys = {fk.name: fk for fk in DriveEntryModel.__table__.foreign_keys}

    assert foreign_keys["fk_drive_entries_parent"].ondelete == "CASCADE"
    assert foreign_keys["fk_drive_entries_file"].ondelete == "CASCADE"


def test_drive_content_maps_search_vector():
    entry = DriveEntry(owner_id="user-1", name="note.md", content_kind="markdown")
    content = DriveContent(entry_id=entry.id, text_content="# 标题", char_count=4)

    model = DriveContentModel.from_domain(content)
    model.updated_at = content.updated_at
    restored = model.to_domain()

    assert restored.entry_id == entry.id
    assert restored.text_content == "# 标题"
    assert isinstance(DriveContentModel.__table__.c.search_vector.type, TSVECTOR)
    assert "ix_drive_contents_search_vector" in {
        index.name for index in DriveContentModel.__table__.indexes
    }


def test_drive_share_unique_constraint_declared():
    names = {
        constraint.name
        for constraint in DriveShareModel.__table__.constraints
        if constraint.name
    }
    assert "uq_drive_shares_entry_grantee" in names


def test_drive_share_round_trip():
    share = DriveShare(
        entry_id="entry-1",
        grantee_user_id="user-2",
        permission="editor",
        created_by="user-1",
    )
    model = DriveShareModel.from_domain(share)
    model.created_at = share.created_at
    restored = model.to_domain()

    assert restored.entry_id == "entry-1"
    assert restored.permission == "editor"


def test_drive_share_link_round_trip_and_expiry():
    link = DriveShareLink(
        entry_id="entry-1",
        token="token-1",
        expires_at=datetime.now() + timedelta(hours=1),
        created_by="user-1",
    )
    model = DriveShareLinkModel.from_domain(link)
    model.created_at = link.created_at
    restored = model.to_domain()

    assert restored.token == "token-1"
    assert restored.is_active is True

    restored.revoked_at = datetime.now()
    assert restored.is_active is False


def test_drive_favorite_composite_primary_key():
    primary_key = DriveFavoriteModel.__table__.primary_key
    assert {column.name for column in primary_key.columns} == {"user_id", "entry_id"}


def test_drive_usage_and_quota_primary_keys():
    assert {column.name for column in DriveUsageModel.__table__.primary_key.columns} == {"user_id"}
    assert {column.name for column in DriveQuotaModel.__table__.primary_key.columns} == {"user_id"}
