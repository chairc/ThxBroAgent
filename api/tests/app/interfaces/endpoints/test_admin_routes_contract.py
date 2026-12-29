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

"""系统管理路由契约测试：路由清单、DTO 映射、分页筛选与错误响应。"""
import json
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.application.admin.models import (
    AdminA2AServerItem,
    AdminAssetImpactResponse,
    AdminMCPServerItem,
    CreateA2AServerRequest,
    CreateMCPServerRequest,
    UpdateA2AServerRequest,
    UpdateEnabledRequest,
    UpdateMCPServerRequest,
)
from app.application.errors.exceptions import AssetDeletionBlockedError
from app.domain.app_config.models.app_config import (
    A2AAuthScheme,
    MCPServerAuthScheme,
    MCPTransport,
)
from app.domain.identity.models.user import User, UserRole
from app.interfaces.http.admin import admin_mcp_routes, admin_routes
from app.interfaces.http.router import create_api_routes


def _route_pairs():
    return {
        (route.path, method)
        for route in create_api_routes().routes
        for method in getattr(route, "methods", set())
        if method != "HEAD"
    }


def test_admin_route_inventory_preserved():
    expected = {
        ("/admin/users", "POST"),
        ("/admin/users", "GET"),
        ("/admin/users/{user_id}/role", "PUT"),
        ("/admin/users/{user_id}/status", "PUT"),
        ("/admin/users/{user_id}/profile", "PUT"),
        ("/admin/users/{user_id}/password", "PUT"),
        ("/admin/users/{user_id}/asset-impact", "GET"),
        ("/admin/users/{user_id}", "DELETE"),
        ("/admin/users/{user_id}/sessions", "GET"),
        ("/admin/mcp-servers", "GET"),
        ("/admin/mcp-servers/health", "GET"),
        ("/admin/mcp-servers/{server_name}/tools", "GET"),
        ("/admin/mcp-servers", "POST"),
        ("/admin/mcp-servers/{server_name}", "PUT"),
        ("/admin/mcp-servers/{server_name}", "DELETE"),
        ("/admin/mcp-servers/{server_name}/enabled", "PUT"),
        ("/admin/a2a-servers", "GET"),
        ("/admin/a2a-servers", "POST"),
        ("/admin/a2a-servers/{a2a_id}", "PUT"),
        ("/admin/a2a-servers/{a2a_id}", "DELETE"),
        ("/admin/a2a-servers/{a2a_id}/enabled", "PUT"),
        ("/admin/users/{user_id}/mcp-permissions", "GET"),
        ("/admin/users/{user_id}/mcp-permissions", "PUT"),
        ("/admin/users/{user_id}/a2a-permissions", "GET"),
        ("/admin/users/{user_id}/a2a-permissions", "PUT"),
        ("/admin/tool-packs", "GET"),
        ("/admin/tool-loading", "GET"),
        ("/admin/user-services/usage", "GET"),
        ("/admin/user-services/mcp-servers/{server_id}/enabled", "POST"),
        ("/admin/user-services/a2a-servers/{server_id}/enabled", "POST"),
        ("/admin/bots/{bot_id}/transfer", "POST"),
        ("/admin/user-services/mcp-servers/{server_name}/transfer", "POST"),
        ("/admin/user-services/a2a-servers/{server_id}/transfer", "POST"),
        ("/admin/assets/overview", "GET"),
        ("/admin/assets/orphans", "GET"),
        ("/admin/assets/orphans/skills/archive", "POST"),
    }
    pairs = _route_pairs()

    assert expected <= pairs
    assert len(expected) == 36


@pytest.mark.asyncio
async def test_delete_user_blocked_returns_unified_fail_payload():
    class _Service:
        async def delete_user(self, user_id, **kwargs):
            raise AssetDeletionBlockedError(
                "blocked",
                impact=AdminAssetImpactResponse(user_id=user_id, exists=True),
                remediation=["archive_assets"],
            )

    response = await admin_routes.delete_user(
        user_id="u2",
        confirm_user_id="u2",
        archive_assets=False,
        revoke_inbound=False,
        force_public=False,
        admin_service=_Service(),
        current_user=User(id="a1", username="admin", role=UserRole.ADMIN),
    )

    assert response.status_code == 409
    payload = json.loads(response.body)
    assert payload["msg"] == "blocked"
    assert payload["data"]["user_id"] == "u2"
    assert payload["data"]["asset_impact"]["exists"] is True
    assert payload["data"]["remediation"] == ["archive_assets"]


@pytest.mark.asyncio
async def test_update_a2a_server_tracks_auth_fields_provided():
    calls = []

    class _Service:
        async def update_a2a_server(self, a2a_id, config, auth_provided=False):
            calls.append((a2a_id, config, auth_provided))

    await admin_routes.update_a2a_server(
        a2a_id="a1",
        request=UpdateA2AServerRequest(base_url="https://new.example.com"),
        admin_service=_Service(),
    )
    await admin_routes.update_a2a_server(
        a2a_id="a1",
        request=UpdateA2AServerRequest(
            auth_scheme="bearer_token", auth_config={"token": "t"},
        ),
        admin_service=_Service(),
    )

    _, first_config, first_auth = calls[0]
    assert first_auth is False
    assert first_config.auth_scheme is A2AAuthScheme.NONE
    _, second_config, second_auth = calls[1]
    assert second_auth is True
    assert second_config.auth_scheme is A2AAuthScheme.BEARER_TOKEN
    assert second_config.auth_config == {"token": "t"}


@pytest.mark.asyncio
async def test_create_and_update_a2a_reject_unknown_auth_scheme():
    class _Service:
        async def create_a2a_server(self, config):
            raise AssertionError("should not be called")

    with pytest.raises(HTTPException) as exc_info:
        await admin_routes.create_a2a_server(
            request=CreateA2AServerRequest(
                base_url="https://x.example.com", auth_scheme="unknown",
            ),
            admin_service=_Service(),
        )

    assert exc_info.value.status_code == 400


@pytest.mark.asyncio
async def test_create_and_update_mcp_derive_auth_scheme_by_category():
    created = []
    updated = []

    class _Service:
        async def create_mcp_server(self, config, server_name):
            created.append((server_name, config))

        async def update_mcp_server(self, server_name, config):
            updated.append((server_name, config))

    await admin_routes.create_mcp_server(
        request=CreateMCPServerRequest(
            server_name="maps", category="platform", url="https://maps.example.com/mcp",
        ),
        admin_service=_Service(),
    )
    await admin_routes.create_mcp_server(
        request=CreateMCPServerRequest(
            server_name="sys", category="system", url="https://sys.example.com/mcp",
        ),
        admin_service=_Service(),
    )
    await admin_routes.update_mcp_server(
        server_name="maps",
        request=UpdateMCPServerRequest(
            category="platform", transport="sse", url="https://maps.example.com/sse",
        ),
        admin_service=_Service(),
    )

    platform_config = created[0][1]
    assert platform_config.requires_auth is True
    assert platform_config.auth_scheme is MCPServerAuthScheme.USER_API_KEY
    system_config = created[1][1]
    assert system_config.requires_auth is False
    assert system_config.auth_scheme is MCPServerAuthScheme.NONE
    updated_config = updated[0][1]
    assert updated_config.category == "platform"
    assert updated_config.transport is MCPTransport.SSE
    assert updated_config.enabled is True
    assert updated_config.cacheable_tools == []


@pytest.mark.asyncio
async def test_list_mcp_and_a2a_servers_filter_and_paginate():
    mcp_servers = [
        AdminMCPServerItem(
            server_name="maps", transport="streamable_http", enabled=True,
            description="Geo", category="platform", platform_name="Geo",
        ),
        AdminMCPServerItem(
            server_name="files", transport="streamable_http", enabled=True,
            description="Docs", category="system",
        ),
    ]
    a2a_servers = [
        AdminA2AServerItem(
            id="a-map", base_url="https://map.example.com", enabled=True,
            category="platform", platform_name="Geo", name="Map",
        ),
        AdminA2AServerItem(
            id="a-doc", base_url="https://doc.example.com", enabled=True,
            category="system", description="Docs",
        ),
    ]

    class _Service:
        async def list_mcp_servers(self):
            return mcp_servers

        async def list_a2a_servers(self):
            return a2a_servers

    mcp_response = await admin_routes.list_mcp_servers(
        page=1, page_size=1, search="geo", admin_service=_Service(),
    )
    assert [s.server_name for s in mcp_response.data.mcp_servers] == ["maps"]
    assert mcp_response.data.pagination.total == 1
    assert mcp_response.data.pagination.total_pages == 1

    a2a_response = await admin_routes.list_a2a_servers(
        page=None, page_size=None, search="doc", admin_service=_Service(),
    )
    assert [s.id for s in a2a_response.data.a2a_servers] == ["a-doc"]
    assert a2a_response.data.pagination is None


@pytest.mark.asyncio
async def test_tool_loading_status_prefers_runtime_and_falls_back_to_config(monkeypatch):
    from app.domain.agents.tools import pack_registry

    runtime_snapshot = SimpleNamespace(
        mode="group",
        requested_groups=["core"],
        loaded_packs={"core": 2},
        total_tools=5,
        degraded_reason="",
    )
    config_snapshot = SimpleNamespace(
        mode="full",
        requested_groups=[],
        loaded_packs={"core": 3},
        total_tools=8,
        degraded_reason="missing",
    )
    monkeypatch.setattr(pack_registry, "get_latest_tool_loading_snapshot", lambda: runtime_snapshot)
    monkeypatch.setattr(pack_registry, "describe_tool_loading", lambda: config_snapshot)

    runtime_response = await admin_routes.get_tool_loading_status()
    assert runtime_response.data.source == "runtime"
    assert runtime_response.data.loaded_packs == {"core": 2}

    monkeypatch.setattr(pack_registry, "get_latest_tool_loading_snapshot", lambda: None)
    config_response = await admin_routes.get_tool_loading_status()
    assert config_response.data.source == "config"
    assert config_response.data.degraded_reason == "missing"


@pytest.mark.asyncio
async def test_mcp_health_snapshot_maps_items_and_replica(monkeypatch):
    from app.domain.agents.tools.mcp_runtime import registry as mcp_registry

    seen_names = []

    class _Registry:
        def health_snapshot(self, names):
            seen_names.extend(names)
            return [{
                "server_name": "maps",
                "state": "ok",
                "registered": True,
                "calls_total": 3,
            }]

    monkeypatch.setattr(mcp_registry, "get_mcp_connection_registry", lambda: _Registry())

    class _Service:
        async def list_mcp_servers(self):
            return [AdminMCPServerItem(
                server_name="maps", transport="streamable_http", enabled=True,
                category="system",
            )]

    response = await admin_routes.get_mcp_servers_health(admin_service=_Service())

    assert seen_names == ["maps"]
    assert response.data.servers[0].server_name == "maps"
    assert response.data.servers[0].state == "ok"
    assert ":" in response.data.replica


@pytest.mark.asyncio
async def test_get_mcp_server_tools_passes_admin_personal_key(monkeypatch):
    calls = []

    async def _fake_user_key(user_id, server_name):
        return "user-key"

    monkeypatch.setattr(admin_mcp_routes, "_get_user_mcp_api_key", _fake_user_key)

    class _Service:
        async def get_mcp_server_tools(self, server_name, user_api_key=None):
            calls.append((server_name, user_api_key))
            return {"tools": ["lookup"]}

    response = await admin_routes.get_mcp_server_tools(
        server_name="maps",
        admin_service=_Service(),
        current_user=User(id="a1", username="admin", role=UserRole.ADMIN),
    )

    assert calls == [("maps", "user-key")]
    assert response.data == {"tools": ["lookup"]}


@pytest.mark.asyncio
async def test_permission_wrappers_map_service_payloads():
    class _Service:
        async def get_user_mcp_permissions(self, user_id):
            return {"mcp_server_names": ["maps"], "api_keys_configured": {"maps": True}}

        async def get_user_a2a_permissions(self, user_id):
            return ["a1", "a2"]

    mcp_response = await admin_routes.get_user_mcp_permissions(
        user_id="u2", admin_service=_Service(),
    )
    assert mcp_response.data.mcp_server_names == ["maps"]
    assert mcp_response.data.api_keys_configured == {"maps": True}

    a2a_response = await admin_routes.get_user_a2a_permissions(
        user_id="u2", admin_service=_Service(),
    )
    assert a2a_response.data.a2a_server_ids == ["a1", "a2"]


@pytest.mark.asyncio
async def test_operator_id_forwarded_for_ownership_and_toggles():
    calls = []

    class _Service:
        async def archive_orphan_skills(self, operator_id=None):
            calls.append(("archive", operator_id))
            return {"archived": 1}

        async def transfer_bot(self, bot_id, to_user_id, operator_id=None):
            calls.append(("bot", bot_id, to_user_id, operator_id))
            return {"id": bot_id}

        async def transfer_user_mcp_server(self, server_name, to_user_id, operator_id=None):
            calls.append(("mcp_transfer", server_name, to_user_id, operator_id))
            return {"id": server_name}

        async def transfer_user_a2a_server(self, server_id, to_user_id, operator_id=None):
            calls.append(("a2a_transfer", server_id, to_user_id, operator_id))
            return {"id": server_id}

        async def set_user_mcp_server_enabled(self, server_id, enabled, operator_id=None):
            calls.append(("mcp_enabled", server_id, enabled, operator_id))
            return {"id": server_id, "enabled": enabled, "owner_user_id": "u2"}

    admin = User(id="a1", username="admin", role=UserRole.ADMIN)

    await admin_routes.archive_orphan_skills(
        admin_service=_Service(), current_user=admin,
    )
    await admin_routes.transfer_bot(
        bot_id="b1",
        request=SimpleNamespace(to_user_id="u2"),
        admin_service=_Service(),
        current_user=admin,
    )
    await admin_routes.set_user_mcp_server_enabled(
        server_id="m1",
        request=UpdateEnabledRequest(enabled=True),
        admin_service=_Service(),
        current_user=admin,
    )

    assert ("archive", "a1") in calls
    assert ("bot", "b1", "u2", "a1") in calls
    assert ("mcp_enabled", "m1", True, "a1") in calls
