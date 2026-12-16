#!/usr/bin/env python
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

"""文件库路由契约单元测试。"""
from datetime import datetime
from types import SimpleNamespace

import pytest

from app.domain.drive.models.drive import DriveContent, DriveEntry, DriveUsage
from app.interfaces.http.drive.drive_routes import (
    create_folder,
    get_entry,
    get_text_content,
    get_usage,
    list_entries,
    update_entry,
    upload_file,
)
from app.interfaces.schemas.drive.drive import (
    DriveEntryUpdateRequest,
    DriveFolderCreateRequest,
)


class _FakeDriveService:
    """记录路由调用的服务替身"""

    def __init__(self) -> None:
        self.calls = []
        self.entry = DriveEntry(
            id="e1",
            owner_id="u1",
            name="notes.md",
            entry_type="file",
            created_at=datetime(2026, 12, 11, 10, 0, 0),
            updated_at=datetime(2026, 12, 11, 10, 0, 0),
        )

    async def list_entries(self, user_id: str, parent_id=None, entry_filter: str = "all"):
        self.calls.append(("list", user_id, parent_id, entry_filter))
        return [self.entry]

    async def get_entry(self, user_id: str, entry_id: str):
        self.calls.append(("get", user_id, entry_id))
        return self.entry

    async def create_folder(self, user_id: str, name: str, parent_id=None):
        self.calls.append(("create_folder", user_id, name, parent_id))
        return self.entry

    async def update_entry(
            self, user_id: str, entry_id: str, name=None, parent_id=None, move_parent=False,
    ):
        self.calls.append(("update", user_id, entry_id, name, parent_id, move_parent))
        return self.entry

    async def get_usage(self, user_id: str):
        self.calls.append(("usage", user_id))
        return DriveUsage(user_id=user_id, used_bytes=42), 1000, 3

    async def upload_file(self, user_id: str, upload_file, parent_id=None):
        self.calls.append(("upload", user_id, upload_file.filename, parent_id))
        return self.entry

    async def get_text_content(self, user_id: str, entry_id: str):
        self.calls.append(("content", user_id, entry_id))
        return self.entry, DriveContent(
            entry_id=entry_id,
            text_content="# 正文",
            char_count=4,
            updated_at=datetime(2026, 12, 11, 10, 0, 1),
        )


@pytest.mark.asyncio
async def test_list_entries_returns_items():
    service = _FakeDriveService()
    response = await list_entries(
        parent_id=None, entry_filter="all", current_user_id="u1", service=service,
    )

    assert response.data.total == 1
    assert response.data.entries[0].entry_id == "e1"
    assert service.calls == [("list", "u1", None, "all")]


@pytest.mark.asyncio
async def test_get_entry_and_create_folder_delegate():
    service = _FakeDriveService()

    detail = await get_entry("e1", current_user_id="u1", service=service)
    created = await create_folder(
        DriveFolderCreateRequest(name="Docs"),
        current_user_id="u1",
        service=service,
    )

    assert detail.data.entry_id == "e1"
    assert created.data.entry_id == "e1"
    assert ("create_folder", "u1", "Docs", None) in service.calls


@pytest.mark.asyncio
async def test_update_entry_only_moves_when_parent_id_is_explicit():
    service = _FakeDriveService()

    await update_entry(
        "e1",
        DriveEntryUpdateRequest(name="renamed.md"),
        current_user_id="u1",
        service=service,
    )
    await update_entry(
        "e1",
        DriveEntryUpdateRequest(parent_id=None),
        current_user_id="u1",
        service=service,
    )

    assert service.calls[0][-1] is False
    assert service.calls[1][-1] is True


@pytest.mark.asyncio
async def test_upload_route_returns_entry():
    service = _FakeDriveService()
    upload = SimpleNamespace(filename="notes.md")

    response = await upload_file(
        file=upload,
        parent_id=None,
        current_user_id="u1",
        service=service,
    )

    assert response.data.entry_id == "e1"
    assert service.calls == [("upload", "u1", "notes.md", None)]


@pytest.mark.asyncio
async def test_get_usage_returns_counts():
    service = _FakeDriveService()
    response = await get_usage(current_user_id="u1", service=service)

    assert response.data.used_bytes == 42
    assert response.data.quota_bytes == 1000
    assert response.data.file_count == 3


@pytest.mark.asyncio
async def test_get_content_returns_entry_version_as_lock_base():
    service = _FakeDriveService()

    response = await get_text_content("e1", current_user_id="u1", service=service)

    assert response.data.text_content == "# 正文"
    # 乐观锁基准必须是保存接口比较的 entry.updated_at, 而非正文行写入时间
    assert response.data.updated_at.replace(tzinfo=None) == service.entry.updated_at
