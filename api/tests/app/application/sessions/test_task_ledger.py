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

"""任务账本投影特征测试：空账本、分组排序、产物聚合、子任务视图与 UoW 边界。"""
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from app.application.sessions.ledger.service import (
    TaskLedgerService,
    build_ledger,
    build_worker_view,
)


def _row(session_id: str, status: str = "running", **extra):
    row = {
        "session_id": session_id,
        "title": f"任务-{session_id}",
        "status": status,
        "latest_message": f"消息-{session_id}",
        "latest_message_at": datetime(2026, 1, 1, 10, 0, 0),
        "updated_at": datetime(2026, 1, 1, 10, 0, 0),
    }
    row.update(extra)
    return row


def test_build_ledger_empty_input_returns_zero_counts():
    result = build_ledger([])

    assert result["running"] == []
    assert result["recent"] == []
    assert result["artifacts"] == []
    assert result["counts"] == {
        "active": 0,
        "running": 0,
        "waiting": 0,
        "pending": 0,
        "recent": 0,
        "artifacts": 0,
        "sessions_scanned": 0,
    }


def test_build_ledger_groups_status_and_sorts_running():
    newer = datetime(2026, 1, 1, 12, 0, 0)
    older = datetime(2026, 1, 1, 9, 0, 0)
    rows = [
        _row("run-old", "running", latest_message_at=older),
        _row("run-new", "running", latest_message_at=newer),
        _row("wait-1", "waiting", latest_message_at=older),
        _row("pend-1", "pending", latest_message_at=newer),
        _row("done-1", "completed"),
        _row("done-2", "completed"),
        _row("no-status", ""),
    ]

    result = build_ledger(rows, recent_limit=10, artifact_limit=10)

    assert [item["session_id"] for item in result["running"]] == [
        "run-new", "run-old", "wait-1", "pend-1",
    ]
    assert [item["session_id"] for item in result["recent"]] == [
        "done-1", "done-2", "no-status",
    ]
    assert result["recent"][-1]["status"] == "pending"
    assert result["counts"] == {
        "active": 4,
        "running": 2,
        "waiting": 1,
        "pending": 1,
        "recent": 3,
        "artifacts": 0,
        "sessions_scanned": 7,
    }
    assert (
        result["counts"]["running"]
        + result["counts"]["waiting"]
        + result["counts"]["pending"]
    ) == result["counts"]["active"]


def test_build_ledger_duplicate_rows_are_projected_consistently():
    row = _row("dup", "running", latest_message_at=datetime(2026, 1, 1, 10, 0, 0))

    result = build_ledger([row, dict(row)])

    assert [item["session_id"] for item in result["running"]] == ["dup", "dup"]
    assert result["counts"]["active"] == 2
    assert result["counts"]["sessions_scanned"] == 2


def test_build_ledger_limits_are_clamped_and_recent_respects_limit():
    rows = [_row(f"done-{index}", "completed") for index in range(3)]

    result = build_ledger(rows, recent_limit=1, artifact_limit=-2)

    assert [item["session_id"] for item in result["recent"]] == ["done-0"]
    assert result["artifacts"] == []
    assert result["counts"]["artifacts"] == 0


def test_build_ledger_artifacts_filter_map_and_limit():
    rows = [_row("s1", "running"), _row("s2", "completed")]
    files_map = {
        "s1": [
            "not-a-dict",
            {"id": "f-hidden", "filename": "a.txt", "is_final": False},
            {"id": "f-failed", "filename": "b.txt", "sync_status": "FAILED"},
            {"id": "f-lost", "filename": "c.txt", "sync_status": "LOST"},
            {
                "id": "f-ok",
                "filename": "d.pdf",
                "extension": "pdf",
                "mime_type": "application/pdf",
                "size": "12",
            },
        ],
        "s2": [
            {"id": "f-two", "filename": "e.md", "sync_status": "SYNCED"},
        ],
        "ignored": [
            {"id": "f-ignored", "filename": "x.txt"},
        ],
    }

    result = build_ledger(rows, files_map=files_map, artifact_limit=2)

    assert [item["file_id"] for item in result["artifacts"]] == ["f-ok", "f-two"]
    first = result["artifacts"][0]
    assert first["filename"] == "d.pdf"
    assert first["size"] == 12
    assert first["sync_status"] == "SYNCED"
    assert first["session_id"] == "s1"
    assert first["session_title"] == "任务-s1"
    assert first["session_time"] == rows[0]["latest_message_at"]
    assert result["counts"]["artifacts"] == 2

    limited = build_ledger(rows, files_map=files_map, artifact_limit=1)
    assert [item["file_id"] for item in limited["artifacts"]] == ["f-ok"]


def test_build_ledger_workers_disabled_empty_and_populated():
    rows = [_row("parent", "running")]
    disabled = build_ledger(rows, worker_rows=None)
    assert "workers" not in disabled["running"][0]

    empty = build_ledger(rows, worker_rows=[])
    assert "workers" not in empty["running"][0]

    worker_rows = [
        {
            "session_id": "w1",
            "parent_session_id": "parent",
            "status": "waiting",
            "title": "子任务1",
        },
        {
            "session_id": "w2",
            "parent_session_id": "parent",
            "status": "running",
        },
        {
            "session_id": "orphan-worker",
            "parent_session_id": "other-parent",
            "status": "running",
        },
    ]
    populated = build_ledger(
        rows, worker_rows=worker_rows, worker_item_limit=1,
    )

    workers = populated["running"][0]["workers"]
    assert workers["total"] == 2
    assert workers["waiting"] == 1
    assert workers["running"] == 1
    assert workers["state"] == "waiting"
    assert len(workers["items"]) == 1
    assert workers["items"][0]["session_id"] == "w1"


def test_build_worker_view_counts_unknown_status_and_defaults():
    rows = [
        {"session_id": "w1", "status": "unknown-status", "title": ""},
        {"session_id": "w2", "status": ""},
        {"session_id": "", "status": "running"},
        {"session_id": "w3", "status": "completed"},
    ]

    view = build_worker_view(rows, item_limit=-1)

    assert view["total"] == 3
    assert view["pending"] == 2
    assert view["running"] == 0
    assert view["waiting"] == 0
    assert view["completed"] == 1
    assert view["state"] == "running"
    assert view["items"] == []

    completed_view = build_worker_view(
        [{"session_id": "w1", "status": "completed"}], item_limit=5,
    )
    assert completed_view["state"] == "completed"
    assert completed_view["items"][0]["title"] == "未命名子任务"
    assert completed_view["items"][0]["status"] == "completed"


def test_build_ledger_signals_and_origin_flags():
    row = _row(
        "s1",
        "running",
        wait_reason="awaiting_user",
        failure_summary="timeout",
        bot_id="bot-1",
    )

    plain = build_ledger([row])["running"][0]
    assert "wait_reason" not in plain
    assert "failure_summary" not in plain
    assert "origin" not in plain

    with_flags = build_ledger(
        [row], include_signals=True, include_origin=True,
    )["running"][0]
    assert with_flags["wait_reason"] == "awaiting_user"
    assert with_flags["failure_summary"] == "timeout"
    assert with_flags["origin"] == "bot"
    assert with_flags["origin_label"] == "Bot 委派"

    empty_signals = build_ledger(
        [_row("s2", "waiting")], include_signals=True,
    )["running"][0]
    assert "wait_reason" not in empty_signals
    assert "failure_summary" not in empty_signals


class _FakeSessionRepo:
    def __init__(self, rows=None, files=None, workers=None, error=None) -> None:
        self.rows = rows or []
        self.files = files or {}
        self.workers = workers or []
        self.error = error
        self.calls = []

    async def get_ledger_rows(self, user_id, limit):
        self.calls.append(("rows", user_id, limit))
        if self.error:
            raise self.error
        return self.rows

    async def get_files_for_sessions(self, session_ids):
        self.calls.append(("files", list(session_ids)))
        return {sid: self.files.get(sid, []) for sid in session_ids}

    async def get_worker_ledger_rows(self, user_id, session_ids):
        self.calls.append(("workers", user_id, list(session_ids)))
        return list(self.workers)


class _FakeProjectRepo:
    def __init__(self, projects=None) -> None:
        self.projects = projects or []

    async def get_by_user(self, user_id):
        return list(self.projects)


class _FakeLedgerUow:
    def __init__(self, session_repo) -> None:
        self.session = session_repo
        self.project = _FakeProjectRepo([
            SimpleNamespace(id="p1", name="项目一"),
        ])
        self.entered = False
        self.exited = False

    async def __aenter__(self):
        self.entered = True
        return self

    async def __aexit__(self, exc_type, exc, tb):
        self.exited = True
        return False


@pytest.mark.asyncio
async def test_task_ledger_service_query_scope_and_worker_toggle():
    rows = [
        _row("run-1", "running", project_id="p1"),
        _row("done-1", "completed"),
    ]
    session_repo = _FakeSessionRepo(rows=rows, files={
        "run-1": [{"id": "f1", "filename": "a.txt"}],
    })
    uow = _FakeLedgerUow(session_repo)
    service = TaskLedgerService(lambda: uow)

    result = await service.get_ledger(
        "u1", recent_limit=50, artifact_limit=20, include_workers=False,
    )

    scan_limit = max(30, min(60, 50 + 20))
    assert session_repo.calls[0] == ("rows", "u1", scan_limit)
    assert session_repo.calls[1] == ("files", ["run-1", "done-1"])
    assert [call[0] for call in session_repo.calls] == ["rows", "files"]
    assert result["running"][0]["project_name"] == "项目一"
    assert [item["file_id"] for item in result["artifacts"]] == ["f1"]
    assert uow.exited is True

    session_repo.calls.clear()
    session_repo.workers = [{
        "session_id": "w1", "parent_session_id": "run-1", "status": "running",
    }]
    result = await service.get_ledger("u1", recent_limit=1, include_workers=True)

    assert session_repo.calls[0] == ("rows", "u1", 30)
    assert [call[0] for call in session_repo.calls] == ["rows", "files", "workers"]
    assert session_repo.calls[2] == ("workers", "u1", ["run-1", "done-1"])
    assert result["running"][0]["workers"]["total"] == 1


@pytest.mark.asyncio
async def test_task_ledger_service_skips_workers_without_candidates():
    session_repo = _FakeSessionRepo(rows=[])
    uow = _FakeLedgerUow(session_repo)
    service = TaskLedgerService(lambda: uow)

    result = await service.get_ledger("u1", include_workers=True)

    assert [call[0] for call in session_repo.calls] == ["rows", "files"]
    assert result["running"] == []


@pytest.mark.asyncio
async def test_task_ledger_service_propagates_repository_errors():
    session_repo = _FakeSessionRepo(error=RuntimeError("db down"))
    uow = _FakeLedgerUow(session_repo)
    service = TaskLedgerService(lambda: uow)

    with pytest.raises(RuntimeError, match="db down"):
        await service.get_ledger("u1")

    assert uow.exited is True
