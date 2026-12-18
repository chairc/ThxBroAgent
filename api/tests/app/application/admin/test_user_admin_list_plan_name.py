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

"""用户管理列表套餐名称解析测试。"""
from types import SimpleNamespace

import pytest

from app.application.admin.services.user_admin_service import UserAdminService
from app.domain.identity.models.user import User, UserRole
from app.domain.subscription.models.plan import Plan


class _FakeUow:
    """仅提供用户列表所需仓储的最小 UoW"""

    def __init__(self) -> None:
        users = [
            User(id="u1", username="alice", phone="", role=UserRole.USER),
            User(id="u2", username="bob", phone="", role=UserRole.USER),
        ]
        self.user = SimpleNamespace(get_all_paginated=self._get_all_paginated)
        self._users = users
        self.permission = SimpleNamespace(
            get_bulk_mcp_permissions=self._empty_bulk,
            get_bulk_a2a_permissions=self._empty_bulk,
        )
        self.organization = SimpleNamespace(
            count_members_by_user_ids=self._empty_counts,
        )
        self.subscription = SimpleNamespace(
            list_active_plan_keys=self._active_plan_keys,
            list_plans=self._list_plans,
        )
        self.access_control = SimpleNamespace(list_platform_roles=self._platform_roles)

    async def _get_all_paginated(self, offset, page_size, mcp_server, a2a_server, role, search):
        return self._users, len(self._users)

    async def _empty_bulk(self, user_ids):
        return {}

    async def _empty_counts(self, user_ids):
        return {}

    async def _active_plan_keys(self, subject_type, user_ids):
        return {"u1": "plan-pro"}

    async def _list_plans(self):
        return [
            Plan(key="plan-pro", name="Pro", scope="personal"),
            Plan(key="plan-max", name="Max", scope="personal"),
        ]

    async def _platform_roles(self):
        return []

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False


@pytest.mark.asyncio
async def test_list_users_resolves_plan_name_from_plan_key():
    """用户列表按 plan_key 批量解析计划名称，无订阅用户为 None"""
    service = UserAdminService(lambda: _FakeUow(), asset_service=object())

    items, pagination = await service.list_users()

    by_id = {item.user_id: item for item in items}
    assert pagination.total == 2
    assert by_id["u1"].plan_key == "plan-pro"
    assert by_id["u1"].plan_name == "Pro"
    assert by_id["u2"].plan_key is None
    assert by_id["u2"].plan_name is None
