"""Tests for the due-account cleanup worker."""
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

    async def collect_file_assets(self, user_id):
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
