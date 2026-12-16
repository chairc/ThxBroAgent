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

"""平台管理员全平台数据范围测试。

平台管理员不再绑定单个平台 MCP：用户列表/会话/服务用量均覆盖全平台，
MCP 权限写入保持"仅密钥"模式（不改变授权勾选）。
"""
import pytest

from app.application.admin.models import (
    AdminUserItem,
    PaginationMeta,
    UpdateUserMcpPermissionsRequest,
)
from app.domain.identity.models.user import User, UserRole
from app.interfaces.http.admin import admin_routes


class _FakeAdminService:
    """记录调用参数的最小管理服务替身"""

    def __init__(self) -> None:
        self.list_users_calls: list[tuple] = []
        self.session_calls: list[tuple] = []
        self.permission_calls: list[tuple] = []
        self.usage_calls: list[tuple] = []

    async def list_users(
            self, page: int, page_size: int, mcp_server, a2a_server, role, search,
    ):
        self.list_users_calls.append((page, page_size, mcp_server, a2a_server, role, search))
        return (
            [AdminUserItem(user_id="u2", username="alice", role="user", is_active=True)],
            PaginationMeta(page=page, page_size=page_size, total=1, total_pages=1),
        )

    async def list_user_sessions(self, user_id: str, operator: User):
        self.session_calls.append((user_id, operator.id))
        return []

    async def set_user_mcp_permissions(
            self, user_id: str, mcp_server_names, api_keys=None, keys_only: bool = False,
    ):
        self.permission_calls.append((user_id, mcp_server_names, api_keys, keys_only))

    async def list_user_service_usage(
            self, kind: str, page: int, page_size: int,
            search=None, owner_user_id=None,
    ):
        self.usage_calls.append((kind, page, page_size, search, owner_user_id))
        return [], PaginationMeta(page=page, page_size=page_size, total=0, total_pages=0)


def _admin_user() -> User:
    """平台管理员（无任何平台绑定字段）"""
    return User(id="a1", username="platform-admin", role=UserRole.ADMIN)


@pytest.mark.asyncio
async def test_platform_admin_list_users_returns_whole_platform():
    """平台管理员无绑定时仍返回用户列表，且筛选参数原样透传"""
    service = _FakeAdminService()
    response = await admin_routes.list_users(
        page=1,
        page_size=20,
        mcp_server="maps",
        a2a_server="a2a-1",
        role="user",
        search="ali",
        admin_service=service,
    )

    assert response.msg == "获取用户列表成功"
    assert len(response.data.users) == 1
    assert service.list_users_calls == [(1, 20, "maps", "a2a-1", "user", "ali")]


@pytest.mark.asyncio
async def test_platform_admin_can_view_user_sessions():
    """平台管理员可查看普通用户会话（超管目标由服务层拒绝），不再要求绑定平台"""
    service = _FakeAdminService()
    admin = _admin_user()
    response = await admin_routes.list_user_sessions(
        user_id="u2",
        admin_service=service,
        current_user=admin,
    )

    assert response.msg == "获取用户会话列表成功"
    assert service.session_calls == [("u2", admin.id)]


@pytest.mark.asyncio
async def test_platform_admin_mcp_permissions_are_keys_only():
    """平台管理员写入 MCP 权限时进入仅密钥模式"""
    service = _FakeAdminService()
    request = UpdateUserMcpPermissionsRequest(
        mcp_server_names=["maps"],
        api_keys={"maps": "secret"},
    )

    await admin_routes.set_user_mcp_permissions(
        user_id="u2",
        request=request,
        admin_service=service,
        current_user=_admin_user(),
    )

    assert service.permission_calls == [("u2", ["maps"], {"maps": "secret"}, True)]


@pytest.mark.asyncio
async def test_super_admin_mcp_permissions_stay_full_mode():
    """超管保持全量模式，可调整授权勾选"""
    service = _FakeAdminService()
    request = UpdateUserMcpPermissionsRequest(mcp_server_names=["maps"])
    super_admin = User(id="s1", username="root", role=UserRole.SUPER_ADMIN)

    await admin_routes.set_user_mcp_permissions(
        user_id="u2",
        request=request,
        admin_service=service,
        current_user=super_admin,
    )

    assert service.permission_calls == [("u2", ["maps"], None, False)]


@pytest.mark.asyncio
async def test_non_super_grantee_mcp_permissions_are_keys_only():
    """非超管（含被授予动作码的普通用户）只能维护个人密钥，不能改授权勾选"""
    service = _FakeAdminService()
    request = UpdateUserMcpPermissionsRequest(mcp_server_names=["maps"])
    grantee = User(id="u3", username="grantee", role=UserRole.USER)

    await admin_routes.set_user_mcp_permissions(
        user_id="u2",
        request=request,
        admin_service=service,
        current_user=grantee,
    )

    assert service.permission_calls == [("u2", ["maps"], None, True)]


@pytest.mark.asyncio
async def test_platform_admin_service_usage_covers_whole_platform():
    """平台管理员服务用量不再附加管理域过滤"""
    service = _FakeAdminService()
    response = await admin_routes.list_user_service_usage(
        kind="mcp",
        page=2,
        page_size=10,
        search="map",
        owner_user_id="u2",
        admin_service=service,
    )

    assert response.data.kind == "mcp"
    assert service.usage_calls == [("mcp", 2, 10, "map", "u2")]
