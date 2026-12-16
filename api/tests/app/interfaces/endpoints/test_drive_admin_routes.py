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

"""管理端资料库配额路由单元测试。"""
from types import SimpleNamespace

import pytest

from app.domain.drive.models.drive import DriveQuota, DriveUsage
from app.interfaces.http.admin.drive_admin_routes import (
    get_default_quota,
    list_user_quotas,
    recompute_user_usage,
    update_default_quota,
    update_user_quota,
)
from app.interfaces.schemas.admin.drive_quota import (
    AdminDriveDefaultQuotaUpdateRequest,
    AdminDriveQuotaUpdateRequest,
)


class _FakeDriveService:
    """管理端配额服务替身"""

    def __init__(self) -> None:
        self.calls = []

    async def list_user_quotas(self, query: str = "", limit: int = 100):
        self.calls.append(("list", query, limit))
        return [{
            "user_id": "u1",
            "username": "alice",
            "phone": "",
            "email": "",
            "used_bytes": 10,
            "quota_bytes": 100,
            "file_count": 2,
        }]

    async def set_user_quota(self, user_id: str, quota_bytes: int, updated_by: str):
        self.calls.append(("set", user_id, quota_bytes, updated_by))
        return DriveQuota(user_id=user_id, quota_bytes=quota_bytes, updated_by=updated_by)

    async def recompute_usage(self, user_id: str):
        self.calls.append(("recompute", user_id))
        return DriveUsage(user_id=user_id, used_bytes=42)


@pytest.mark.asyncio
async def test_list_user_quotas_route():
    service = _FakeDriveService()

    response = await list_user_quotas(
        query="alice", limit=10, service=service,
    )

    assert response.data.users[0].user_id == "u1"
    assert service.calls == [("list", "alice", 10)]


@pytest.mark.asyncio
async def test_update_and_recompute_routes():
    service = _FakeDriveService()
    admin = SimpleNamespace(id="admin-1")

    updated = await update_user_quota(
        "u1",
        AdminDriveQuotaUpdateRequest(quota_bytes=2048),
        current_user=admin,
        service=service,
    )
    recomputed = await recompute_user_usage(
        "u1", service=service,
    )

    assert updated.data.quota_bytes == 2048
    assert recomputed.data.used_bytes == 42
    assert service.calls == [("set", "u1", 2048, "admin-1"), ("recompute", "u1")]


class _FakeSettingsService:
    """系统设置服务替身: 只保留默认配额覆盖键"""

    def __init__(self, overrides=None) -> None:
        self.overrides = dict(overrides or {})
        self.calls = []

    async def get_admin_settings(self):
        return {"overrides": dict(self.overrides), "effective": {}}

    async def update_settings(self, values, updated_by):
        self.calls.append((dict(values), updated_by))
        for key, value in values.items():
            if value is None:
                self.overrides.pop(key, None)
            else:
                self.overrides[key] = value
        return {"overrides": dict(self.overrides), "effective": {}}


@pytest.mark.asyncio
async def test_default_quota_routes():
    settings = _FakeSettingsService({
        "library_config.default_quota_bytes": 512,
        "app_name": "ThxBro",
    })
    admin = SimpleNamespace(id="admin-1")

    fetched = await get_default_quota(settings_service=settings)
    assert fetched.data.quota_bytes == 512

    updated = await update_default_quota(
        AdminDriveDefaultQuotaUpdateRequest(quota_bytes=2048),
        current_user=admin,
        settings_service=settings,
    )
    assert updated.data.quota_bytes == 2048
    assert settings.calls == [
        ({"library_config.default_quota_bytes": 2048}, "admin-1"),
    ]

    cleared = await update_default_quota(
        AdminDriveDefaultQuotaUpdateRequest(quota_bytes=None),
        current_user=admin,
        settings_service=settings,
    )
    assert cleared.data.quota_bytes is None
    assert "app_name" in settings.overrides
