# -*- coding: utf-8 -*-
"""管理端资料库配额路由单元测试。"""
from types import SimpleNamespace

import pytest

from app.domain.drive.models.drive import DriveQuota, DriveUsage
from app.interfaces.http.admin.drive_admin_routes import (
    list_user_quotas,
    recompute_user_usage,
    update_user_quota,
)
from app.interfaces.schemas.admin.drive_quota import AdminDriveQuotaUpdateRequest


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
        query="alice", limit=10, _admin=object(), service=service,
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
        current_admin=admin,
        service=service,
    )
    recomputed = await recompute_user_usage(
        "u1", _admin=admin, service=service,
    )

    assert updated.data.quota_bytes == 2048
    assert recomputed.data.used_bytes == 42
    assert service.calls == [("set", "u1", 2048, "admin-1"), ("recompute", "u1")]
