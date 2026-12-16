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

"""Tests for the due-account cleanup worker."""
from unittest.mock import AsyncMock, Mock

import pytest

from app.application.identity.deletion.cleanup import AccountCleanupService


class FakeCleanupRepository:
    def __init__(self, due_ids=None) -> None:
        self.due_ids = list(due_ids or [])
        self.files = {"user-1": [("file-1", "objects/file-1.txt")]}
        self.purged: list[tuple[str, list[str]]] = []
        self.released: list[str] = []

    async def claim_due_user(self, now, lease_seconds, max_attempts):
        return self.due_ids.pop(0) if self.due_ids else None

    async def collect_file_assets(self, user_id, archived_ids=None):
        return self.files.get(user_id, [])

    async def purge_user(self, user_id, file_ids):
        self.purged.append((user_id, file_ids))

    async def release_claim(self, user_id):
        self.released.append(user_id)


class FakeUow:
    def __init__(self, repo) -> None:
        self.account_cleanup = repo

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False


class FakeStorage:
    def __init__(self, fail: bool = False) -> None:
        self.deleted: list[str] = []
        self.fail = fail

    async def delete_object(self, key):
        if self.fail:
            raise RuntimeError("storage down")
        self.deleted.append(key)


@pytest.mark.asyncio
async def test_cleanup_deletes_objects_before_purging_rows():
    repo = FakeCleanupRepository(["user-1"])
    storage = FakeStorage()
    service = AccountCleanupService(lambda: FakeUow(repo), lambda: storage)

    result = await service.run_once()

    assert result == {"cleaned": 1, "failed": 0}
    assert storage.deleted == ["objects/file-1.txt"]
    assert repo.purged == [("user-1", ["file-1"])]


@pytest.mark.asyncio
async def test_storage_failure_releases_claim_and_keeps_rows():
    repo = FakeCleanupRepository(["user-1"])
    service = AccountCleanupService(lambda: FakeUow(repo), lambda: FakeStorage(fail=True))

    result = await service.run_once()

    assert result == {"cleaned": 0, "failed": 1}
    assert repo.purged == []
    assert repo.released == ["user-1"]


@pytest.mark.asyncio
async def test_missing_storage_with_files_is_retried():
    repo = FakeCleanupRepository(["user-1"])
    service = AccountCleanupService(lambda: FakeUow(repo), lambda: None)

    result = await service.run_once()

    assert result == {"cleaned": 0, "failed": 1}
    assert repo.purged == []
    assert repo.released == ["user-1"]


@pytest.mark.asyncio
async def test_no_due_accounts_is_a_noop():
    repo = FakeCleanupRepository([])
    service = AccountCleanupService(lambda: FakeUow(repo), lambda: FakeStorage())

    result = await service.run_once()

    assert result == {"cleaned": 0, "failed": 0}


@pytest.mark.asyncio
async def test_archived_assets_survive_failure_until_purge_commits() -> None:
    repo = FakeCleanupRepository(["user-1"])
    uow = FakeUow(repo)
    uow.user = AsyncMock()
    uow.user.get_by_id.return_value = None
    storage = FakeStorage(fail=True)
    index = AsyncMock()
    index.load.return_value = {"file-1"}
    service = AccountCleanupService(Mock(return_value=uow), Mock(return_value=storage), index)
    assert await service.run_once() == {"cleaned": 0, "failed": 1}
    index.forget.assert_not_called()
    storage.fail = False
    repo.due_ids.append("user-1")
    assert await service.run_once() == {"cleaned": 1, "failed": 0}
    index.forget.assert_awaited_once_with("user-1")
