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

"""文件库应用服务单元测试。"""
from datetime import datetime, timedelta, timezone
from io import BytesIO
from types import SimpleNamespace
from typing import Dict, List, Optional

import pytest

from app.application.drive import drive_access_mixin as drive_access_module
from app.application.drive import drive_entries_mixin as drive_entries_module
from app.application.drive import drive_sharing_mixin as drive_sharing_module
from app.application.drive.service import (
    DriveService,
    normalize_entry_name,
    normalize_utc,
)
from app.application.errors.exceptions import (
    BadRequestError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    PayloadTooLargeError,
    QuotaExceededError,
    ServiceUnavailableError,
    TooManyRequestsError,
)
from app.domain.drive.models.drive import (
    DriveContent,
    DriveEntry,
    DriveQuota,
    DriveShare,
    DriveShareLink,
    DriveUsage,
)
from app.domain.files.models.file import File


class _FakeUploadFile:
    """UploadFile 替身"""

    def __init__(self, filename: str, content: bytes) -> None:
        self.filename = filename
        self._content = content
        self._offset = 0

    async def seek(self, offset: int) -> None:
        self._offset = offset

    async def read(self) -> bytes:
        return self._content[self._offset:]


class _FakeFileStorage:
    """对象存储替身"""

    def __init__(self) -> None:
        self.uploaded = []
        self.deleted = []
        self.fail_delete = False
        self.file = File(
            id="f1",
            filename="uploaded",
            key="files/2026/12/11/f1.bin",
            size=10,
            mime_type="application/octet-stream",
        )

    async def upload_file(self, upload_file, file_id: str = "") -> File:
        self.uploaded.append(upload_file)
        return self.file

    async def download_file(self, file_id: str):
        return BytesIO(b"payload"), self.file

    async def get_download_url(self, file_id: str) -> str:
        return "https://example.com/presigned"

    async def delete_object(self, key: str) -> None:
        if self.fail_delete:
            raise RuntimeError("storage unavailable")
        self.deleted.append(key)

    async def health_check(self) -> str:
        return "probe"


class _FakeFileRepository:
    """文件元数据仓储替身"""

    def __init__(self) -> None:
        self.files: Dict[str, File] = {}
        self.deleted: List[str] = []

    async def get_by_id(self, file_id: str) -> Optional[File]:
        return self.files.get(file_id)

    async def delete(self, file_id: str) -> None:
        self.deleted.append(file_id)


class _FakeUserRepository:
    """用户仓储替身"""

    def __init__(self) -> None:
        self.users: Dict[str, object] = {}

    async def get_by_id(self, user_id: str):
        return self.users.get(user_id)

    async def get_all(self):
        return list(self.users.values())


class _FakeKnowledgeRepository:
    """知识库仓储替身(仅配额相关)"""

    def __init__(self, document_bytes: int = 0) -> None:
        self.document_bytes = document_bytes

    async def sum_document_bytes(self, user_id: str) -> int:
        return self.document_bytes


class _FakeDriveRepository:
    """文件库仓储替身：只实现服务用到的读取与写入形态"""

    def __init__(self) -> None:
        self.entries: Dict[str, DriveEntry] = {}
        self.contents: Dict[str, DriveContent] = {}
        self.shares: Dict[tuple, DriveShare] = {}
        self.links: Dict[str, DriveShareLink] = {}
        self.inherited: Dict[tuple, str] = {}
        self.duplicate: Optional[DriveEntry] = None
        self.descendants: List[str] = []
        self.file_ids: List[str] = []
        self.saved: List[DriveEntry] = []
        self.deleted: List[str] = []
        self.export_file_ids: List[tuple] = []
        self.favorite_entries: List[DriveEntry] = []
        self.favorite_calls: List[tuple] = []
        self.shared_entries: List[DriveEntry] = []
        self.search_result: List[DriveEntry] = []
        self.last_search: Optional[dict] = None
        self.subtree_bytes = 0
        self.usage_deltas: List[tuple] = []
        self.recompute_extra: Optional[int] = None
        self.usage = DriveUsage(user_id="u1", used_bytes=10)
        self.quota = DriveQuota(user_id="u1", quota_bytes=100)
        self.file_count = 2

    def add_entry(self, entry: DriveEntry) -> None:
        self.entries[entry.id] = entry

    async def get_entry(self, entry_id: str) -> Optional[DriveEntry]:
        return self.entries.get(entry_id)

    async def get_share(self, entry_id: str, grantee_user_id: str) -> Optional[DriveShare]:
        return self.shares.get((entry_id, grantee_user_id))

    async def get_inherited_permission(self, entry_id: str, user_id: str) -> Optional[str]:
        return self.inherited.get((entry_id, user_id))

    async def find_child_by_name(
            self, owner_id: str, parent_id: Optional[str], name: str, exclude_id: str = "",
    ) -> Optional[DriveEntry]:
        if self.duplicate is None or self.duplicate.id == exclude_id:
            return None
        return self.duplicate

    async def save_entry(self, entry: DriveEntry) -> None:
        self.entries[entry.id] = entry
        self.saved.append(entry)

    async def save_content(self, content: DriveContent, vector_text: str = "") -> None:
        self.contents[content.entry_id] = content

    async def get_content(self, entry_id: str) -> Optional[DriveContent]:
        return self.contents.get(entry_id)

    async def delete_entry(self, entry_id: str) -> None:
        self.deleted.append(entry_id)

    async def list_descendant_ids(self, entry_id: str) -> List[str]:
        return list(self.descendants)

    async def list_file_ids(self, entry_id: str) -> List[str]:
        return list(self.file_ids)

    async def sum_subtree_bytes(self, entry_id: str) -> int:
        return self.subtree_bytes

    async def set_export_file_id(self, entry_id: str, file_id: Optional[str]) -> None:
        self.export_file_ids.append((entry_id, file_id))
        entry = self.entries.get(entry_id)
        if entry is not None:
            entry.file_id = file_id

    async def list_entries(self, owner_id: str, parent_id: Optional[str]) -> List[DriveEntry]:
        return [
            entry for entry in self.entries.values()
            if entry.owner_id == owner_id and entry.parent_id == parent_id
        ]

    async def list_favorite_entries(self, user_id: str) -> List[DriveEntry]:
        return list(self.favorite_entries)

    async def set_favorite(self, user_id: str, entry_id: str, favorite: bool) -> None:
        self.favorite_calls.append((user_id, entry_id, favorite))

    async def list_shared_entries(self, user_id: str) -> List[DriveEntry]:
        return list(self.shared_entries)

    async def search_entries(
            self, user_id: str, query_text: str, query_tokens: str, limit: int,
    ) -> List[DriveEntry]:
        self.last_search = {
            "user_id": user_id,
            "query_text": query_text,
            "query_tokens": query_tokens,
            "limit": limit,
        }
        return list(self.search_result)

    async def save_share(self, share: DriveShare) -> None:
        self.shares[(share.entry_id, share.grantee_user_id)] = share

    async def list_shares(self, entry_id: str) -> List[DriveShare]:
        return [
            share for (share_entry_id, _), share in self.shares.items()
            if share_entry_id == entry_id
        ]

    async def delete_share(self, entry_id: str, grantee_user_id: str) -> None:
        self.shares.pop((entry_id, grantee_user_id), None)

    async def save_share_link(self, link: DriveShareLink) -> None:
        self.links[link.token] = link

    async def get_share_link_by_token(self, token: str) -> Optional[DriveShareLink]:
        return next((link for link in self.links.values() if link.token == token), None)

    async def get_share_link(self, link_id: str) -> Optional[DriveShareLink]:
        return next((link for link in self.links.values() if link.id == link_id), None)

    async def list_share_links(self, entry_id: str) -> List[DriveShareLink]:
        return [link for link in self.links.values() if link.entry_id == entry_id]

    async def revoke_share_link(self, link_id: str) -> None:
        link = await self.get_share_link(link_id)
        if link is not None:
            link.revoked_at = datetime.now()

    async def get_usage(self, user_id: str) -> DriveUsage:
        return self.usage

    async def get_usage_for_update(self, user_id: str) -> DriveUsage:
        return self.usage

    async def add_usage(self, user_id: str, delta_bytes: int) -> None:
        self.usage_deltas.append((user_id, delta_bytes))
        self.usage.used_bytes = max(self.usage.used_bytes + delta_bytes, 0)

    async def recompute_usage(self, user_id: str, extra_bytes: int = 0) -> DriveUsage:
        self.recompute_extra = extra_bytes
        self.usage.used_bytes = extra_bytes + self.file_count
        return self.usage

    async def set_quota(self, user_id: str, quota_bytes: int, updated_by: str) -> DriveQuota:
        self.quota = DriveQuota(
            user_id=user_id, quota_bytes=quota_bytes, updated_by=updated_by,
        )
        return self.quota

    async def get_quota(self, user_id: str) -> Optional[DriveQuota]:
        return self.quota

    async def sum_entry_sizes(self, owner_id: str):
        return self.file_count, self.usage.used_bytes


class _FakeUow:
    """UoW 替身"""

    def __init__(
            self,
            repo: _FakeDriveRepository,
            files: _FakeFileRepository,
            users: _FakeUserRepository,
            knowledge: Optional[_FakeKnowledgeRepository] = None,
    ) -> None:
        self.drive = repo
        self.file = files
        self.user = users
        self.knowledge = knowledge or _FakeKnowledgeRepository()

    async def __aenter__(self) -> "_FakeUow":
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> bool:
        return False


class _FakeRedisClient:
    """外链限流 Redis 客户端替身"""

    def __init__(self, count: int = 1) -> None:
        self.count = count
        self.expire_calls: List[tuple] = []

    async def incr(self, key: str) -> int:
        return self.count

    async def expire(self, key: str, seconds: int) -> bool:
        self.expire_calls.append((key, seconds))
        return True


def _service(
        repo: _FakeDriveRepository,
        storage: Optional[_FakeFileStorage] = None,
        files: Optional[_FakeFileRepository] = None,
        users: Optional[_FakeUserRepository] = None,
        knowledge: Optional[_FakeKnowledgeRepository] = None,
) -> DriveService:
    return DriveService(
        uow_factory=lambda: _FakeUow(
            repo,
            files or _FakeFileRepository(),
            users or _FakeUserRepository(),
            knowledge,
        ),
        file_storage=storage or _FakeFileStorage(),
    )


def test_normalize_entry_name_trims_and_rejects_invalid():
    assert normalize_entry_name("  notes  ") == "notes"

    with pytest.raises(BadRequestError):
        normalize_entry_name("   ")
    with pytest.raises(BadRequestError):
        normalize_entry_name("a/b")
    with pytest.raises(BadRequestError):
        normalize_entry_name("..")


@pytest.mark.asyncio
async def test_create_folder_success():
    repo = _FakeDriveRepository()
    folder = await _service(repo).create_folder("u1", "  Docs  ")

    assert folder.name == "Docs"
    assert folder.owner_id == "u1"
    assert folder.is_folder is True
    assert repo.saved == [folder]


@pytest.mark.asyncio
async def test_create_folder_rejects_duplicate_and_non_folder_parent():
    repo = _FakeDriveRepository()
    repo.duplicate = DriveEntry(owner_id="u1", name="Docs", entry_type="folder")
    with pytest.raises(ConflictError):
        await _service(repo).create_folder("u1", "Docs")

    file_entry = DriveEntry(owner_id="u1", name="a.txt", entry_type="file")
    repo.entries[file_entry.id] = file_entry
    repo.duplicate = None
    with pytest.raises(BadRequestError):
        await _service(repo).create_folder("u1", "Docs", parent_id=file_entry.id)


@pytest.mark.asyncio
async def test_create_folder_rejects_foreign_parent():
    repo = _FakeDriveRepository()
    parent = DriveEntry(owner_id="other", name="shared", entry_type="folder")
    repo.entries[parent.id] = parent

    with pytest.raises(ForbiddenError):
        await _service(repo).create_folder("u1", "Docs", parent_id=parent.id)


@pytest.mark.asyncio
async def test_update_entry_moves_to_root_and_renames():
    repo = _FakeDriveRepository()
    folder = DriveEntry(owner_id="u1", name="old", entry_type="folder")
    repo.entries[folder.id] = folder

    updated = await _service(repo).update_entry(
        "u1", folder.id, name="new", parent_id=None, move_parent=True,
    )

    assert updated.name == "new"
    assert updated.parent_id is None


@pytest.mark.asyncio
async def test_update_entry_rejects_move_into_descendant():
    repo = _FakeDriveRepository()
    root = DriveEntry(owner_id="u1", name="root", entry_type="folder")
    child = DriveEntry(owner_id="u1", name="child", entry_type="folder", parent_id=root.id)
    repo.entries[root.id] = root
    repo.entries[child.id] = child
    repo.descendants = [child.id]

    with pytest.raises(BadRequestError):
        await _service(repo).update_entry(
            "u1", root.id, parent_id=child.id, move_parent=True,
        )


@pytest.mark.asyncio
async def test_update_entry_rejects_duplicate_name():
    repo = _FakeDriveRepository()
    entry = DriveEntry(owner_id="u1", name="a.txt", entry_type="file")
    repo.entries[entry.id] = entry
    repo.duplicate = DriveEntry(owner_id="u1", name="b.txt", entry_type="file")

    with pytest.raises(ConflictError):
        await _service(repo).update_entry("u1", entry.id, name="b.txt")


@pytest.mark.asyncio
async def test_get_entry_hides_foreign_entry():
    repo = _FakeDriveRepository()
    entry = DriveEntry(owner_id="other", name="a.txt", entry_type="file")
    repo.entries[entry.id] = entry

    with pytest.raises(NotFoundError):
        await _service(repo).get_entry("u1", entry.id)


@pytest.mark.asyncio
async def test_get_entry_allows_shared_viewer():
    repo = _FakeDriveRepository()
    entry = DriveEntry(owner_id="other", name="a.txt", entry_type="file")
    repo.entries[entry.id] = entry
    repo.shares[(entry.id, "u1")] = DriveShare(
        entry_id=entry.id, grantee_user_id="u1", permission="viewer", created_by="other",
    )

    result = await _service(repo).get_entry("u1", entry.id)
    assert result.id == entry.id


@pytest.mark.asyncio
async def test_delete_entry_requires_owner():
    repo = _FakeDriveRepository()
    entry = DriveEntry(owner_id="other", name="a.txt", entry_type="file")
    repo.entries[entry.id] = entry

    with pytest.raises(ForbiddenError):
        await _service(repo).delete_entry("u1", entry.id)
    assert repo.deleted == []


@pytest.mark.asyncio
async def test_get_usage_returns_usage_quota_and_count():
    repo = _FakeDriveRepository()
    usage, quota_bytes, file_count = await _service(repo).get_usage("u1")

    assert usage.used_bytes == 10
    assert quota_bytes == 100
    assert file_count == 2


@pytest.mark.asyncio
async def test_upload_text_file_stores_content():
    repo = _FakeDriveRepository()
    storage = _FakeFileStorage()
    upload = _FakeUploadFile("notes.md", "# hello".encode("utf-8"))

    entry = await _service(repo, storage).upload_file("u1", upload)

    assert entry.entry_type == "file"
    assert entry.content_kind == "markdown"
    assert entry.file_id == storage.file.id
    assert repo.contents[entry.id].text_content == "# hello"
    assert storage.uploaded == [upload]


@pytest.mark.asyncio
async def test_upload_rejects_over_limit(monkeypatch):
    repo = _FakeDriveRepository()
    upload = _FakeUploadFile("big.bin", b"0123456789")
    monkeypatch.setattr(
        drive_entries_module,
        "get_settings",
        lambda: SimpleNamespace(library_max_file_bytes=5),
    )

    with pytest.raises(PayloadTooLargeError):
        await _service(repo).upload_file("u1", upload)
    assert repo.saved == []


@pytest.mark.asyncio
async def test_upload_extraction_failure_degrades():
    repo = _FakeDriveRepository()
    upload = _FakeUploadFile("broken.docx", b"not-a-zip")

    entry = await _service(repo).upload_file("u1", upload)

    assert entry.index_status == "failed"
    assert repo.contents[entry.id].text_content == ""


@pytest.mark.asyncio
async def test_download_url_and_stream():
    repo = _FakeDriveRepository()
    entry = DriveEntry(owner_id="u1", name="a.bin", entry_type="file", file_id="f1")
    repo.entries[entry.id] = entry
    storage = _FakeFileStorage()
    service = _service(repo, storage)

    url = await service.get_download_url("u1", entry.id)
    data, file_info = await service.download_file("u1", entry.id)

    assert url == "https://example.com/presigned"
    assert data.read() == b"payload"
    assert file_info.id == "f1"


@pytest.mark.asyncio
async def test_delete_entry_cleans_objects_and_file_rows():
    repo = _FakeDriveRepository()
    entry = DriveEntry(owner_id="u1", name="a.bin", entry_type="file", file_id="f1")
    repo.entries[entry.id] = entry
    repo.file_ids = ["f1"]
    files = _FakeFileRepository()
    files.files["f1"] = File(id="f1", filename="a.bin", key="files/a.bin")
    storage = _FakeFileStorage()

    await _service(repo, storage, files).delete_entry("u1", entry.id)

    assert storage.deleted == ["files/a.bin"]
    assert files.deleted == ["f1"]
    assert repo.deleted == [entry.id]


@pytest.mark.asyncio
async def test_create_text_file_adds_extension_and_content():
    repo = _FakeDriveRepository()

    entry = await _service(repo).create_text_file(
        "u1", "note", "markdown", content="# hi",
    )

    assert entry.name == "note.md"
    assert entry.content_kind == "markdown"
    assert entry.size_bytes == len("# hi".encode("utf-8"))
    assert repo.contents[entry.id].text_content == "# hi"


@pytest.mark.asyncio
async def test_create_text_file_rejects_unknown_format():
    repo = _FakeDriveRepository()

    with pytest.raises(BadRequestError):
        await _service(repo).create_text_file("u1", "note", "pdf")


@pytest.mark.asyncio
async def test_save_text_content_updates_and_invalidates_snapshot():
    repo = _FakeDriveRepository()
    version = datetime(2026, 1, 1, 0, 0, 0)
    entry = DriveEntry(
        owner_id="u1",
        name="a.md",
        entry_type="file",
        content_kind="markdown",
        file_id="old",
        updated_at=version,
    )
    repo.entries[entry.id] = entry
    files = _FakeFileRepository()
    files.files["old"] = File(id="old", filename="a.md", key="files/a.md")
    storage = _FakeFileStorage()

    updated = await _service(repo, storage, files).save_text_content(
        "u1", entry.id, "# new", version,
    )

    assert updated.file_id is None
    assert updated.size_bytes == len("# new".encode("utf-8"))
    assert repo.contents[entry.id].text_content == "# new"
    assert files.deleted == ["old"]
    assert storage.deleted == ["files/a.md"]


@pytest.mark.asyncio
async def test_save_text_content_rejects_stale_version():
    repo = _FakeDriveRepository()
    entry = DriveEntry(
        owner_id="u1",
        name="a.md",
        entry_type="file",
        content_kind="markdown",
        updated_at=datetime(2026, 1, 1, 0, 0, 0),
    )
    repo.entries[entry.id] = entry

    with pytest.raises(ConflictError):
        await _service(repo).save_text_content(
            "u1", entry.id, "new", datetime(2026, 1, 2, 0, 0, 0),
        )


@pytest.mark.asyncio
async def test_save_text_content_rejects_binary_entry():
    repo = _FakeDriveRepository()
    entry = DriveEntry(owner_id="u1", name="a.bin", entry_type="file", content_kind="binary")
    repo.entries[entry.id] = entry

    with pytest.raises(BadRequestError):
        await _service(repo).save_text_content(
            "u1", entry.id, "new", entry.updated_at,
        )


@pytest.mark.asyncio
async def test_ensure_attachment_creates_text_snapshot():
    repo = _FakeDriveRepository()
    entry = DriveEntry(
        owner_id="u1", name="a.md", entry_type="file", content_kind="markdown",
    )
    repo.entries[entry.id] = entry
    repo.contents[entry.id] = DriveContent(entry_id=entry.id, text_content="# hi")
    storage = _FakeFileStorage()

    file_info = await _service(repo, storage).ensure_attachment("u1", entry.id)

    assert file_info.id == storage.file.id
    assert storage.uploaded[-1].filename == "a.md"
    assert repo.export_file_ids == [(entry.id, storage.file.id)]
    assert entry.file_id == storage.file.id


@pytest.mark.asyncio
async def test_text_download_creates_snapshot():
    repo = _FakeDriveRepository()
    entry = DriveEntry(
        owner_id="u1", name="a.md", entry_type="file", content_kind="markdown",
    )
    repo.entries[entry.id] = entry
    repo.contents[entry.id] = DriveContent(entry_id=entry.id, text_content="# hi")

    url = await _service(repo).get_download_url("u1", entry.id)

    assert url == "https://example.com/presigned"
    assert repo.export_file_ids == [(entry.id, "f1")]


@pytest.mark.asyncio
async def test_list_entries_supports_favorite_and_shared_filters():
    repo = _FakeDriveRepository()
    entry = DriveEntry(owner_id="u1", name="a.md", entry_type="file")
    repo.favorite_entries = [entry]
    repo.shared_entries = [entry]
    service = _service(repo)

    favorite = await service.list_entries("u1", None, "favorite")
    shared = await service.list_entries("u1", None, "shared")

    assert favorite == [entry]
    assert shared == [entry]


@pytest.mark.asyncio
async def test_search_entries_builds_tokens_and_caps_limit():
    repo = _FakeDriveRepository()
    repo.search_result = [DriveEntry(owner_id="u1", name="报告.md", entry_type="file")]

    result = await _service(repo).search_entries("u1", "  报告  ", 500)

    assert result == repo.search_result
    assert repo.last_search["query_text"] == "报告"
    assert repo.last_search["query_tokens"] != ""
    assert repo.last_search["limit"] == 100


@pytest.mark.asyncio
async def test_set_favorite_requires_view_permission():
    repo = _FakeDriveRepository()
    entry = DriveEntry(owner_id="u1", name="a.md", entry_type="file")
    repo.entries[entry.id] = entry

    await _service(repo).set_favorite("u1", entry.id, True)

    assert repo.favorite_calls == [("u1", entry.id, True)]


@pytest.mark.asyncio
async def test_add_share_validates_permission_and_grantee():
    repo = _FakeDriveRepository()
    users = _FakeUserRepository()
    entry = DriveEntry(owner_id="u1", name="a.md", entry_type="file")
    repo.entries[entry.id] = entry

    with pytest.raises(BadRequestError):
        await _service(repo, users=users).add_share("u1", entry.id, "u2", "admin")
    with pytest.raises(BadRequestError):
        await _service(repo, users=users).add_share("u1", entry.id, "u1", "viewer")
    with pytest.raises(NotFoundError):
        await _service(repo, users=users).add_share("u1", entry.id, "u2", "viewer")

    users.users["u2"] = object()
    share = await _service(repo, users=users).add_share("u1", entry.id, "u2", "editor")
    assert share.permission == "editor"
    assert repo.shares[(entry.id, "u2")].permission == "editor"


@pytest.mark.asyncio
async def test_inherited_editor_can_save_content():
    repo = _FakeDriveRepository()
    version = datetime(2026, 1, 1, 0, 0, 0)
    entry = DriveEntry(
        owner_id="other",
        name="a.md",
        entry_type="file",
        content_kind="markdown",
        updated_at=version,
    )
    repo.entries[entry.id] = entry
    repo.inherited[(entry.id, "u1")] = "editor"

    updated = await _service(repo).save_text_content("u1", entry.id, "# new", version)

    assert updated.content_hash


@pytest.mark.asyncio
async def test_create_share_link_only_for_files_and_hashes_password():
    repo = _FakeDriveRepository()
    folder = DriveEntry(owner_id="u1", name="folder", entry_type="folder")
    file_entry = DriveEntry(owner_id="u1", name="a.md", entry_type="file")
    repo.entries[folder.id] = folder
    repo.entries[file_entry.id] = file_entry
    service = _service(repo)

    with pytest.raises(BadRequestError):
        await service.create_share_link("u1", folder.id)

    link = await service.create_share_link("u1", file_entry.id, password="secret")
    assert link.token
    assert link.password_hash
    assert link.password_hash != "secret"


@pytest.mark.asyncio
async def test_public_link_rejects_expired_and_wrong_password():
    repo = _FakeDriveRepository()
    entry = DriveEntry(owner_id="u1", name="a.md", entry_type="file")
    repo.entries[entry.id] = entry
    service = _service(repo)
    link = await service.create_share_link("u1", entry.id, password="secret")

    with pytest.raises(ForbiddenError):
        await service.resolve_public_link(link.token, "wrong")

    link.expires_at = datetime.now() - timedelta(seconds=1)
    with pytest.raises(NotFoundError):
        await service.resolve_public_link(link.token, "secret")


@pytest.mark.asyncio
async def test_public_download_text_entry_creates_snapshot():
    repo = _FakeDriveRepository()
    entry = DriveEntry(
        owner_id="u1", name="a.md", entry_type="file", content_kind="markdown",
    )
    repo.entries[entry.id] = entry
    repo.contents[entry.id] = DriveContent(entry_id=entry.id, text_content="# hi")
    storage = _FakeFileStorage()
    service = _service(repo, storage)
    link = await service.create_share_link("u1", entry.id)

    data, file_info = await service.download_public(link.token)

    assert data.read() == b"payload"
    assert file_info.id == storage.file.id
    assert repo.export_file_ids == [(entry.id, storage.file.id)]


@pytest.mark.asyncio
async def test_upload_rejects_when_quota_exceeded(monkeypatch):
    monkeypatch.setenv("LIBRARY_QUOTA_ENFORCE_ENABLED", "on")
    repo = _FakeDriveRepository()
    repo.quota = DriveQuota(user_id="u1", quota_bytes=5)
    repo.usage = DriveUsage(user_id="u1", used_bytes=0)
    storage = _FakeFileStorage()

    with pytest.raises(QuotaExceededError):
        await _service(repo, storage).upload_file(
            "u1", _FakeUploadFile("a.txt", b"0123456789"),
        )
    assert repo.saved == []
    assert storage.uploaded == []


@pytest.mark.asyncio
async def test_upload_and_create_add_usage(monkeypatch):
    monkeypatch.setenv("LIBRARY_QUOTA_ENFORCE_ENABLED", "on")
    repo = _FakeDriveRepository()
    repo.quota = DriveQuota(user_id="u1", quota_bytes=1000)
    repo.usage = DriveUsage(user_id="u1", used_bytes=0)
    service = _service(repo)

    await service.upload_file("u1", _FakeUploadFile("a.txt", b"0123"))
    await service.create_text_file("u1", "b", "markdown", content="# hi")

    assert repo.usage_deltas == [("u1", 4), ("u1", 4)]


@pytest.mark.asyncio
async def test_delete_entry_subtracts_subtree_bytes():
    repo = _FakeDriveRepository()
    entry = DriveEntry(owner_id="u1", name="folder", entry_type="folder")
    repo.entries[entry.id] = entry
    repo.subtree_bytes = 42

    await _service(repo).delete_entry("u1", entry.id)

    assert ("u1", -42) in repo.usage_deltas


@pytest.mark.asyncio
async def test_get_usage_uses_global_default_quota(monkeypatch):
    repo = _FakeDriveRepository()
    repo.quota = None
    monkeypatch.setattr(
        drive_access_module,
        "get_override",
        lambda key, default=0: 500 if key == "library_config.default_quota_bytes" else default,
    )

    _, quota_bytes, _ = await _service(repo).get_usage("u1")

    assert quota_bytes == 500


@pytest.mark.asyncio
async def test_recompute_usage_includes_knowledge_bytes():
    repo = _FakeDriveRepository()
    knowledge = _FakeKnowledgeRepository(document_bytes=120)

    usage = await _service(repo, knowledge=knowledge).recompute_usage("u1")

    assert repo.recompute_extra == 120
    assert usage.used_bytes == 122


@pytest.mark.asyncio
async def test_set_user_quota_and_list_user_quotas():
    repo = _FakeDriveRepository()
    users = _FakeUserRepository()
    users.users["u1"] = SimpleNamespace(
        id="u1", username="alice", phone="13800000000", email="a@example.com",
    )
    service = _service(repo, users=users)

    quota = await service.set_user_quota("u1", 2048, "admin")
    rows = await service.list_user_quotas("alice")

    assert quota.quota_bytes == 2048
    assert rows[0]["user_id"] == "u1"
    assert rows[0]["quota_bytes"] == 2048


def test_normalize_utc_converts_aware_datetime_to_naive_utc():
    aware = datetime(2026, 1, 1, 8, 0, 0, tzinfo=timezone(timedelta(hours=8)))

    converted = normalize_utc(aware)

    assert converted.tzinfo is None
    assert converted == datetime(2026, 1, 1, 0, 0, 0)


@pytest.mark.asyncio
async def test_update_entry_rejects_move_into_itself():
    repo = _FakeDriveRepository()
    folder = DriveEntry(owner_id="u1", name="folder", entry_type="folder")
    repo.entries[folder.id] = folder

    with pytest.raises(BadRequestError):
        await _service(repo).update_entry(
            "u1", folder.id, parent_id=folder.id, move_parent=True,
        )


@pytest.mark.asyncio
async def test_viewer_cannot_save_text_content():
    repo = _FakeDriveRepository()
    entry = DriveEntry(
        owner_id="other",
        name="a.md",
        entry_type="file",
        content_kind="markdown",
        updated_at=datetime(2026, 1, 1, 0, 0, 0),
    )
    repo.entries[entry.id] = entry
    repo.inherited[(entry.id, "u1")] = "viewer"

    with pytest.raises(NotFoundError):
        await _service(repo).save_text_content(
            "u1", entry.id, "# new", datetime(2026, 1, 1, 0, 0, 0),
        )
    assert entry.id not in repo.contents


@pytest.mark.asyncio
async def test_delete_entry_continues_when_object_delete_fails():
    repo = _FakeDriveRepository()
    entry = DriveEntry(owner_id="u1", name="a.bin", entry_type="file", file_id="f1")
    repo.entries[entry.id] = entry
    repo.file_ids = ["f1"]
    repo.subtree_bytes = 10
    files = _FakeFileRepository()
    files.files["f1"] = File(id="f1", filename="a.bin", key="files/a.bin")
    storage = _FakeFileStorage()
    storage.fail_delete = True

    await _service(repo, storage, files).delete_entry("u1", entry.id)

    assert storage.deleted == []
    assert files.deleted == ["f1"]
    assert repo.deleted == [entry.id]
    assert ("u1", -10) in repo.usage_deltas


@pytest.mark.asyncio
async def test_grant_agent_write_requires_editor_and_reports_unavailable(monkeypatch):
    repo = _FakeDriveRepository()
    entry = DriveEntry(owner_id="other", name="a.md", entry_type="file")
    repo.entries[entry.id] = entry
    repo.shares[(entry.id, "u1")] = DriveShare(
        entry_id=entry.id, grantee_user_id="u1", permission="viewer", created_by="other",
    )

    with pytest.raises(NotFoundError):
        await _service(repo).grant_agent_write("u1", entry.id, "sess-1")

    owner_entry = DriveEntry(owner_id="u1", name="b.md", entry_type="file")
    repo.entries[owner_entry.id] = owner_entry

    async def _grant_false(session_id, entry_id):
        return False

    monkeypatch.setattr(
        drive_sharing_module, "write_agent_grant", _grant_false,
    )
    with pytest.raises(ServiceUnavailableError):
        await _service(repo).grant_agent_write("u1", owner_entry.id, "sess-1")

    granted = []

    async def _grant_true(session_id, entry_id):
        granted.append((session_id, entry_id))
        return True

    monkeypatch.setattr(
        drive_sharing_module, "write_agent_grant", _grant_true,
    )
    await _service(repo).grant_agent_write("u1", owner_entry.id, "sess-1")
    assert granted == [("sess-1", owner_entry.id)]


@pytest.mark.asyncio
async def test_revoke_share_link_requires_existing_link_and_owner():
    repo = _FakeDriveRepository()
    service = _service(repo)

    with pytest.raises(NotFoundError):
        await service.revoke_share_link("u1", "missing-link")

    entry = DriveEntry(owner_id="other", name="a.md", entry_type="file")
    repo.entries[entry.id] = entry
    repo.links["tok"] = DriveShareLink(
        entry_id=entry.id, token="tok", created_by="other",
    )
    with pytest.raises(ForbiddenError):
        await service.revoke_share_link("u1", repo.links["tok"].id)


@pytest.mark.asyncio
async def test_resolve_public_link_rejects_revoked_and_rate_limited(monkeypatch):
    repo = _FakeDriveRepository()
    entry = DriveEntry(owner_id="u1", name="a.md", entry_type="file")
    repo.entries[entry.id] = entry
    service = _service(repo)
    link = await service.create_share_link("u1", entry.id)
    link.revoked_at = datetime.now()

    with pytest.raises(NotFoundError):
        await service.resolve_public_link(link.token)

    monkeypatch.setattr(
        drive_sharing_module,
        "get_redis",
        lambda: SimpleNamespace(client=_FakeRedisClient(count=61)),
    )
    with pytest.raises(TooManyRequestsError):
        await service.resolve_public_link("any-token", client_ip="1.2.3.4")

    def _broken_redis():
        raise RuntimeError("redis unavailable")

    monkeypatch.setattr(drive_sharing_module, "get_redis", _broken_redis)
    with pytest.raises(NotFoundError):
        await service.resolve_public_link("missing-token", client_ip="1.2.3.4")


@pytest.mark.asyncio
async def test_public_download_binary_entry_returns_file():
    repo = _FakeDriveRepository()
    entry = DriveEntry(owner_id="u1", name="a.bin", entry_type="file", file_id="f1")
    repo.entries[entry.id] = entry
    storage = _FakeFileStorage()
    service = _service(repo, storage)
    link = await service.create_share_link("u1", entry.id)
    data, file_info = await service.download_public(link.token)

    assert data.read() == b"payload"
    assert file_info.id == "f1"
    assert storage.uploaded == []


@pytest.mark.asyncio
async def test_list_user_quotas_page_filters_and_slices():
    repo = _FakeDriveRepository()
    users = _FakeUserRepository()
    users.users["u1"] = SimpleNamespace(
        id="u1", username="alice", phone="13800000000", email="a@example.com",
    )
    users.users["u2"] = SimpleNamespace(
        id="u2", username="bob", phone="13900000000", email="b@example.com",
    )
    service = _service(repo, users=users)

    rows, total = await service.list_user_quotas_page("ALI", page=1, page_size=1)
    assert total == 1
    assert [row["user_id"] for row in rows] == ["u1"]

    rows, total = await service.list_user_quotas_page("", page=2, page_size=1)
    assert total == 2
    assert len(rows) == 1

    rows, total = await service.list_user_quotas_page("", page=0, page_size=0)
    assert total == 2
    assert rows == []
