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

"""文件库 Agent 工具单元测试。"""
from datetime import datetime

import pytest

from app.domain.agents.tools import drive as drive_tool_module
from app.domain.agents.tools.drive import DriveTool
from app.domain.agents.tools.pack_registry import TOOL_PACK_INDEX
from app.domain.agents.tools.tool_effect import ToolEffect, classify_tool_effect
from app.domain.drive.models.drive import DriveContent, DriveEntry


class _FakeDriveAgentService:
    """文件库 Agent 端口替身"""

    def __init__(self) -> None:
        self.entry = DriveEntry(
            id="e1",
            owner_id="u1",
            name="notes.md",
            entry_type="file",
            content_kind="markdown",
            updated_at=datetime(2026, 12, 11, 10, 0, 0),
        )
        self.content = DriveContent(
            entry_id="e1",
            text_content="# hello",
            char_count=7,
            updated_at=datetime(2026, 12, 11, 10, 0, 0),
        )
        self.calls = []

    async def list_entries(self, user_id, parent_id=None, entry_filter="all"):
        self.calls.append(("list", user_id, parent_id, entry_filter))
        return [self.entry]

    async def search_entries(self, user_id, query, limit=50):
        self.calls.append(("search", user_id, query, limit))
        return [self.entry]

    async def get_text_content(self, user_id, entry_id):
        self.calls.append(("get_content", user_id, entry_id))
        return self.entry, self.content

    async def create_text_file(self, user_id, name, file_format, parent_id=None, content=""):
        self.calls.append(("create", user_id, name, file_format, parent_id, content))
        return self.entry

    async def save_text_content(self, user_id, entry_id, content, base_updated_at):
        self.calls.append(("save", user_id, entry_id, content, base_updated_at))
        return self.entry


@pytest.mark.asyncio
async def test_list_and_search_drive_files():
    service = _FakeDriveAgentService()
    tool = DriveTool(service, "u1", "s1")

    listed = await tool.list_drive_files()
    searched = await tool.search_drive_files("hello", 10)

    assert listed.success is True
    assert listed.data[0]["file_id"] == "e1"
    assert searched.success is True
    assert service.calls[0] == ("list", "u1", None, "all")
    assert service.calls[1] == ("search", "u1", "hello", 10)


@pytest.mark.asyncio
async def test_search_rejects_empty_query():
    tool = DriveTool(_FakeDriveAgentService(), "u1", "s1")

    result = await tool.search_drive_files("   ")

    assert result.success is False


@pytest.mark.asyncio
async def test_read_drive_file_returns_content():
    tool = DriveTool(_FakeDriveAgentService(), "u1", "s1")

    result = await tool.read_drive_file("e1")

    assert result.success is True
    assert result.data["content"] == "# hello"
    assert result.data["truncated"] is False


@pytest.mark.asyncio
async def test_read_binary_file_returns_metadata_only():
    service = _FakeDriveAgentService()
    service.entry = DriveEntry(
        id="e2", owner_id="u1", name="a.bin", entry_type="file", content_kind="binary",
    )
    service.content = DriveContent(entry_id="e2", text_content="")
    tool = DriveTool(service, "u1", "s1")

    result = await tool.read_drive_file("e2")

    assert result.success is True
    assert result.data["content"] == ""
    assert "metadata" in result.message.lower() or "元信息" in result.message


@pytest.mark.asyncio
async def test_create_drive_file_delegates():
    service = _FakeDriveAgentService()
    tool = DriveTool(service, "u1", "s1")

    result = await tool.create_drive_file("notes", "markdown", "# hi")

    assert result.success is True
    assert service.calls[0][0] == "create"
    assert service.calls[0][2] == "notes"


@pytest.mark.asyncio
async def test_update_requires_session_grant(monkeypatch):
    service = _FakeDriveAgentService()
    tool = DriveTool(service, "u1", "s1")

    async def _no_grant(session_id, entry_id):
        return False

    monkeypatch.setattr(drive_tool_module, "has_agent_write_grant", _no_grant)

    result = await tool.update_drive_file("e1", "# new")

    assert result.success is False
    assert service.calls == []


@pytest.mark.asyncio
async def test_update_with_grant_saves_content(monkeypatch):
    service = _FakeDriveAgentService()
    tool = DriveTool(service, "u1", "s1")

    async def _granted(session_id, entry_id):
        return True

    monkeypatch.setattr(drive_tool_module, "has_agent_write_grant", _granted)

    result = await tool.update_drive_file("e1", "# new")

    assert result.success is True
    assert service.calls[-1][0] == "save"
    assert service.calls[-1][3] == "# new"


def test_drive_pack_and_effects_registered():
    assert TOOL_PACK_INDEX["drive"].optional is True
    assert classify_tool_effect("list_drive_files") is ToolEffect.READ
    assert classify_tool_effect("read_drive_file") is ToolEffect.READ
    assert classify_tool_effect("update_drive_file") is ToolEffect.WRITE
