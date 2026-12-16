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

"""资料库-文件库开关默认值与关闭态测试。"""
import pytest
from fastapi import HTTPException

from app.core.features import (
    is_library_agent_tools_enabled,
    is_library_enabled,
    is_library_share_link_enabled,
)
from app.interfaces.http.admin.app_config_routes import get_ui_features
from app.interfaces.http.drive.drive_routes import (
    require_library_enabled,
    require_share_link_enabled,
)
from app.interfaces.http.router import create_api_routes
from app.interfaces.middleware.auth import _PUBLIC_PATH_PREFIXES


def test_library_flag_defaults_on_and_off_override(monkeypatch):
    monkeypatch.delenv("LIBRARY_ENABLED", raising=False)
    assert is_library_enabled() is True
    monkeypatch.setenv("LIBRARY_ENABLED", "off")
    assert is_library_enabled() is False


def test_library_guard_returns_404_when_off(monkeypatch):
    monkeypatch.setenv("LIBRARY_ENABLED", "off")
    with pytest.raises(HTTPException) as error:
        require_library_enabled()
    assert error.value.status_code == 404


def test_library_guard_passes_when_on(monkeypatch):
    monkeypatch.setenv("LIBRARY_ENABLED", "on")
    assert require_library_enabled() is None


def test_drive_router_is_registered_and_knowledge_route_unchanged():
    paths = {route.path for route in create_api_routes().routes}
    assert "/drive/entries" in paths
    assert "/drive/search" in paths
    assert "/drive/usage" in paths
    assert "/drive/public/{token}" in paths
    assert "/admin/drive/users" in paths
    assert "/knowledge" in paths


def test_share_link_flag_defaults_off_and_guard_returns_404(monkeypatch):
    monkeypatch.delenv("LIBRARY_SHARE_LINK_ENABLED", raising=False)
    assert is_library_share_link_enabled() is False
    with pytest.raises(HTTPException) as error:
        require_share_link_enabled()
    assert error.value.status_code == 404


def test_public_drive_path_is_auth_whitelisted():
    assert "/api/drive/public/" in _PUBLIC_PATH_PREFIXES


def test_agent_tools_flag_defaults_on_and_off_override(monkeypatch):
    monkeypatch.delenv("LIBRARY_AGENT_TOOLS_ENABLED", raising=False)
    assert is_library_agent_tools_enabled() is True
    monkeypatch.setenv("LIBRARY_AGENT_TOOLS_ENABLED", "off")
    assert is_library_agent_tools_enabled() is False


@pytest.mark.asyncio
async def test_ui_features_exposes_library_flag(monkeypatch):
    monkeypatch.delenv("LIBRARY_ENABLED", raising=False)
    monkeypatch.delenv("LIBRARY_QUOTA_ENFORCE_ENABLED", raising=False)
    monkeypatch.delenv("LIBRARY_AGENT_TOOLS_ENABLED", raising=False)
    response = await get_ui_features(_user=object())
    assert response.data["library"] is True
    assert response.data["library_quota_enforce"] is True
    assert response.data["library_share_link"] is False
    assert response.data["library_agent_tools"] is True

    for key in ("LIBRARY_ENABLED", "LIBRARY_QUOTA_ENFORCE_ENABLED", "LIBRARY_AGENT_TOOLS_ENABLED"):
        monkeypatch.setenv(key, "off")
    response = await get_ui_features(_user=object())
    assert response.data["library"] is False
    assert response.data["library_quota_enforce"] is False
    assert response.data["library_agent_tools"] is False
