#!/usr/bin/env python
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

"""用户端套餐积分与充值/升级路由委托测试。"""
import pytest

from app.core.features import is_credits_recharge_enabled
from app.interfaces.http.admin.subscription_routes import (
    cancel_user_subscription,
    get_credit_usage,
)
from app.interfaces.http.user_subscription.routes import (
    RechargeRequest,
    UpgradeRequest,
    get_usage,
    recharge,
    upgrade,
)


class _FakeCreditService:
    """记录路由调用的积分服务替身"""

    def __init__(self) -> None:
        self.calls = []

    async def recharge_credits(self, user_id, amount, payment_channel=None):
        self.calls.append(("recharge", user_id, amount, payment_channel))
        return {
            "grant_id": "g1",
            "amount": amount,
            "balance_after": amount,
            "remaining": amount,
            "payment_channel": payment_channel or "internal",
            "status": "completed",
        }

    async def upgrade_plan(self, user_id, plan_key):
        self.calls.append(("upgrade", user_id, plan_key))
        return {
            "plan_key": plan_key,
            "plan_name": "Max",
            "scope": "personal",
            "subscription_status": "active",
            "effective_at": None,
            "effective_until": None,
        }

    async def list_usage(self, user_id, page=1, page_size=20):
        self.calls.append(("usage", user_id, page, page_size))
        return {
            "items": [],
            "total": 0,
            "page": page,
            "page_size": page_size,
            "summary": {"turn_count": 0, "total_tokens": 0, "credits_consumed": 0},
        }

    async def admin_usage(self, owner_type, owner_id, page=1, page_size=20):
        self.calls.append(("admin_usage", owner_type, owner_id, page, page_size))
        return {
            "items": [],
            "total": 0,
            "page": page,
            "page_size": page_size,
            "summary": {"turn_count": 0, "total_tokens": 0, "credits_consumed": 0},
        }


class _FakeAdminService:
    """管理服务替身"""

    def __init__(self) -> None:
        self.credit_calls = []
        self.cancel_calls = []

    async def get_credit_usage(self, owner_type, owner_id, page=1, page_size=20):
        self.credit_calls.append((owner_type, owner_id, page, page_size))
        return {"items": [], "total": 0, "page": page, "page_size": page_size, "summary": {}}

    async def cancel_user_subscription(self, user_id, operator=None):
        self.cancel_calls.append((user_id, getattr(operator, "id", None)))
        return {
            "subject_type": "user",
            "subject_id": user_id,
            "plan_key": "p1",
            "plan_name": "Pro",
            "status": "canceled",
            "canceled_at": "2026-12-21T00:00:00+00:00",
            "expired_grants": 1,
        }


def test_recharge_feature_defaults_on_and_can_disable(monkeypatch):
    """充值/升级接口默认开启，显式 off 关闭"""
    monkeypatch.delenv("CREDITS_RECHARGE_ENABLED", raising=False)
    assert is_credits_recharge_enabled() is True
    monkeypatch.setenv("CREDITS_RECHARGE_ENABLED", "off")
    assert is_credits_recharge_enabled() is False


@pytest.mark.asyncio
async def test_user_subscription_routes_delegate_to_credit_service():
    """充值、升级与用量查询路由委托给积分服务并返回统一响应体"""
    service = _FakeCreditService()

    recharge_res = await recharge(
        RechargeRequest(amount=50.5, payment_channel="alipay"), None, "u1", service,
    )
    upgrade_res = await upgrade(UpgradeRequest(plan_key="p-max"), None, "u1", service)
    usage_res = await get_usage(page=2, page_size=10, _flag=None, user_id="u1", credit_service=service)

    assert recharge_res.code == 200
    assert recharge_res.data["amount"] == 50.5
    assert upgrade_res.code == 200
    assert upgrade_res.data["plan_key"] == "p-max"
    assert usage_res.code == 200
    assert service.calls == [
        ("recharge", "u1", 50.5, "alipay"),
        ("upgrade", "u1", "p-max"),
        ("usage", "u1", 2, 10),
    ]


@pytest.mark.asyncio
async def test_admin_credit_usage_route_delegates_to_admin_service():
    """管理端 token 用量路由按用户/组织维度委托查询"""
    admin_service = _FakeAdminService()

    result = await get_credit_usage(
        owner_type="org", owner_id="org1", page=1, page_size=20,
        _flag=None, admin_service=admin_service,
    )

    assert result.code == 200
    assert admin_service.credit_calls == [("org", "org1", 1, 20)]


@pytest.mark.asyncio
async def test_admin_cancel_user_subscription_route_delegates_to_admin_service():
    """管理端取消用户套餐路由委托管理服务并透传操作者"""
    from types import SimpleNamespace

    admin_service = _FakeAdminService()
    operator = SimpleNamespace(id="admin-1")

    result = await cancel_user_subscription(
        user_id="u1", _flag=None, admin_service=admin_service, current_user=operator,
    )

    assert result.code == 200
    assert result.msg == "Subscription canceled"
    assert result.data["status"] == "canceled"
    assert result.data["plan_key"] == "p1"
    assert admin_service.cancel_calls == [("u1", "admin-1")]
