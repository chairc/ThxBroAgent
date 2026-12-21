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

"""订阅管理子服务取消套餐测试（内存假 UoW）。"""
from datetime import datetime, timedelta, timezone

import pytest

from app.application.admin.services.subscription_admin_service import (
    SubscriptionAdminService,
)
from app.application.errors.exceptions import BadRequestError, NotFoundError
from app.domain.identity.models.user import User, UserRole
from app.domain.subscription.models.credit import (
    CreditDirection,
    CreditGrant,
    CreditGrantStatus,
    CreditSourceType,
)
from app.domain.subscription.models.plan import (
    Plan,
    Subscription,
    SubscriptionStatus,
    SubscriptionSubjectType,
)


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class FakeUserRepo:
    """用户仓储（仅取消套餐所需查询）"""

    def __init__(self, users) -> None:
        self.users = {user.id: user for user in users}

    async def get_by_id_for_update(self, user_id):
        """按 ID 加锁查询用户"""
        return self.users.get(user_id)


class FakeSubscriptionRepo:
    """内存订阅读写"""

    def __init__(self, plans, subscriptions) -> None:
        self.plans = plans
        self.subscriptions = subscriptions

    async def get_plan(self, plan_key):
        """按计划标识查询"""
        return self.plans.get(plan_key)

    async def get_active_subscription(self, subject_type, subject_id):
        """查询生效订阅"""
        sub = self.subscriptions.get((subject_type, subject_id))
        if sub and sub.status == SubscriptionStatus.ACTIVE:
            return sub
        return None

    async def save_subscription(self, subscription):
        """保存订阅（同主体旧 active 置 canceled）"""
        for key, existing in list(self.subscriptions.items()):
            if (
                key[0] == subscription.subject_type.value
                and existing.subject_id == subscription.subject_id
                and existing.status == SubscriptionStatus.ACTIVE
                and existing.id != subscription.id
            ):
                existing.status = SubscriptionStatus.CANCELED
        self.subscriptions[(subscription.subject_type.value, subscription.subject_id)] = subscription


class FakeCreditRepo:
    """内存积分仓储"""

    def __init__(self) -> None:
        self.grants = {}
        self.ledger = []

    async def list_grants(self, owner_type, owner_id):
        """列出主体全部额度授予"""
        return [
            grant for grant in self.grants.values()
            if grant.owner_type == owner_type and grant.owner_id == owner_id
        ]

    async def save_grant(self, grant):
        """保存授予"""
        self.grants[grant.id] = grant

    async def append_ledger(self, entry):
        """追加流水"""
        self.ledger.append(entry)


class FakeAuthzAuditRepo:
    """内存授权审计仓储"""

    def __init__(self) -> None:
        self.events = []

    async def add(self, event):
        """追加审计事件"""
        self.events.append(event)


class FakeUow:
    """单事务工作单元：记录提交状态并支持异常回滚断言"""

    def __init__(self, users=None, plans=None, subscriptions=None, grants=None) -> None:
        self.user = FakeUserRepo(users or [])
        self.subscription = FakeSubscriptionRepo(plans or {}, subscriptions or {})
        self.credit = FakeCreditRepo()
        for grant in grants or []:
            self.credit.grants[grant.id] = grant
        self.authz_audit = FakeAuthzAuditRepo()
        self.committed = False
        self.rolled_back = False

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        if exc_type is None:
            await self.commit()
        else:
            await self.rollback()
        return False

    async def commit(self):
        self.committed = True

    async def rollback(self):
        self.rolled_back = True


def _plan() -> Plan:
    return Plan(
        key="p-pro", name="Pro", rank=10, scope="personal",
        entitlements={"credits.monthly": 100, "credits.token_rate": 10},
    )


def _subscription() -> Subscription:
    return Subscription(
        subject_type=SubscriptionSubjectType.USER,
        subject_id="u1",
        plan_key="p-pro",
        status=SubscriptionStatus.ACTIVE,
        started_at=_now() - timedelta(days=5),
        current_period_end=_now() + timedelta(days=25),
        created_by="admin-1",
    )


def _grant(grant_id: str, source: CreditSourceType, plan_key: str = "p-pro") -> CreditGrant:
    return CreditGrant(
        id=grant_id,
        owner_type="user",
        owner_id="u1",
        source=source,
        plan_key=plan_key,
        amount=100,
        consumed=40,
        period_start=_now() - timedelta(days=5),
        period_end=_now() + timedelta(days=25),
        status=CreditGrantStatus.ACTIVE,
        created_at=_now() - timedelta(days=5),
        updated_at=_now() - timedelta(days=5),
    )


@pytest.mark.asyncio
async def test_cancel_user_subscription_updates_tables_and_writes_audit():
    """取消套餐：订阅 canceled + 有效期截止 + 周期额度过期 + 流水 + 审计同事务"""
    operator = User(id="admin-1", username="ops", role=UserRole.ADMIN)
    uow = FakeUow(
        users=[User(id="u1", username="alice", role=UserRole.USER)],
        plans={"p-pro": _plan()},
        subscriptions={("user", "u1"): _subscription()},
        grants=[
            _grant("g-cycle", CreditSourceType.PLAN_CYCLE),
            _grant("g-recharge", CreditSourceType.RECHARGE, plan_key=""),
        ],
    )
    service = SubscriptionAdminService(lambda: uow)

    result = await service.cancel_user_subscription("u1", operator=operator)

    # 订阅状态与有效期
    active = await uow.subscription.get_active_subscription("user", "u1")
    raw_sub = uow.subscription.subscriptions[("user", "u1")]
    assert active is None
    assert raw_sub.status == SubscriptionStatus.CANCELED
    assert raw_sub.current_period_end is not None
    assert raw_sub.current_period_end <= _now() + timedelta(seconds=5)
    # 周期额度作废并记账，非周期额度保持不变
    cycle = uow.credit.grants["g-cycle"]
    recharge = uow.credit.grants["g-recharge"]
    assert cycle.status == CreditGrantStatus.EXPIRED
    assert recharge.status == CreditGrantStatus.ACTIVE
    expire_entries = [
        entry for entry in uow.credit.ledger
        if entry.direction == CreditDirection.EXPIRE
    ]
    assert len(expire_entries) == 1
    assert expire_entries[0].amount == -60
    assert expire_entries[0].reason == "period_expire"
    # 审计
    assert len(uow.authz_audit.events) == 1
    event = uow.authz_audit.events[0]
    assert event.action == "subscription.cancel"
    assert event.actor_user_id == "admin-1"
    assert event.actor_role == "admin"
    assert event.target_type == "user"
    assert event.target_user_id == "u1"
    assert event.detail["plan_key"] == "p-pro"
    assert event.detail["plan_name"] == "Pro"
    assert event.detail["previous_status"] == "active"
    assert event.detail["previous_period_end"] is not None
    assert event.detail["result"] == "canceled"
    assert event.detail["canceled_at"] is not None
    assert event.detail["expired_grants"] == 1
    # 事务提交与返回 DTO
    assert uow.committed is True
    assert result.status == "canceled"
    assert result.plan_key == "p-pro"
    assert result.plan_name == "Pro"
    assert result.expired_grants == 1
    assert result.canceled_at is not None


@pytest.mark.asyncio
async def test_cancel_user_subscription_raises_when_no_active_subscription():
    """无生效订阅时拒绝取消"""
    uow = FakeUow(users=[User(id="u1", username="alice", role=UserRole.USER)])
    service = SubscriptionAdminService(lambda: uow)

    with pytest.raises(BadRequestError):
        await service.cancel_user_subscription("u1")

    assert uow.rolled_back is True
    assert uow.authz_audit.events == []


@pytest.mark.asyncio
async def test_cancel_user_subscription_raises_when_user_missing():
    """用户不存在返回 404 语义异常"""
    uow = FakeUow()
    service = SubscriptionAdminService(lambda: uow)

    with pytest.raises(NotFoundError):
        await service.cancel_user_subscription("missing")

    assert uow.rolled_back is True


@pytest.mark.asyncio
async def test_cancel_user_subscription_rolls_back_on_failure(monkeypatch):
    """任一步失败时事务不提交，整体回滚"""
    uow = FakeUow(
        users=[User(id="u1", username="alice", role=UserRole.USER)],
        plans={"p-pro": _plan()},
        subscriptions={("user", "u1"): _subscription()},
        grants=[_grant("g-cycle", CreditSourceType.PLAN_CYCLE)],
    )
    service = SubscriptionAdminService(lambda: uow)

    async def boom(*args, **kwargs):
        raise RuntimeError("expire failed")

    monkeypatch.setattr(service._grant_service, "expire_cycle_grants", boom)

    with pytest.raises(RuntimeError):
        await service.cancel_user_subscription("u1")

    assert uow.committed is False
    assert uow.rolled_back is True
    assert uow.authz_audit.events == []
