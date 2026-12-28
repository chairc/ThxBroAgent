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

"""积分额度应用服务测试（假 UoW）。"""
from datetime import datetime, timedelta, timezone

import pytest

from app.application.admin.services.credit_service import CreditService
from app.application.admin.services.subscription_grant_service import (
    SubscriptionGrantService,
)
from app.application.errors.exceptions import (
    BadRequestError,
    CreditsExhaustedError,
    CreditsUnavailableError,
)
from app.domain.identity.models.organization import (
    Organization,
    OrganizationMember,
    OrganizationMemberStatus,
    OrganizationStatus,
)
from app.domain.identity.models.user import User, UserRole
from app.domain.subscription.models.credit import (
    CreditDirection,
    CreditGrant,
    CreditGrantStatus,
    CreditSourceType,
    TurnUsageRecord,
    TurnUsageSummary,
)
from app.domain.subscription.models.plan import (
    Plan,
    Subscription,
    SubscriptionStatus,
    SubscriptionSubjectType,
)


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class FakeCreditRepo:
    """内存积分仓储"""

    def __init__(self) -> None:
        self.grants = {}
        self.ledger = []
        self.turn_usage = []

    async def list_grants(self, owner_type, owner_id):
        return [g for g in self.grants.values() if g.owner_type == owner_type and g.owner_id == owner_id]

    async def get_grant(self, grant_id):
        return self.grants.get(grant_id)

    async def find_cycle_grant(self, owner_type, owner_id, plan_key, period_start=None):
        for grant in self.grants.values():
            if (
                grant.owner_type == owner_type
                and grant.owner_id == owner_id
                and grant.plan_key == plan_key
                and grant.source == CreditSourceType.PLAN_CYCLE
                and grant.period_start == period_start
            ):
                return grant
        return None

    async def save_grant(self, grant):
        self.grants[grant.id] = grant

    async def consume_grant(self, grant_id, amount):
        grant = self.grants.get(grant_id)
        if grant is None or grant.status != CreditGrantStatus.ACTIVE:
            return False
        if grant.consumed + amount > grant.amount:
            return False
        grant.consumed += amount
        return True

    async def list_ledger(self, owner_type, owner_id, limit=20, offset=0):
        rows = [e for e in self.ledger if e.owner_type == owner_type and e.owner_id == owner_id]
        return rows[offset:offset + limit], len(rows)

    async def append_ledger(self, entry):
        self.ledger.append(entry)

    async def delete_by_owner(self, owner_type, owner_id):
        return None

    async def save_turn_usage(self, record: TurnUsageRecord) -> None:
        self.turn_usage.append(record)

    async def list_turn_usage(
            self, *, user_id=None, org_id=None, limit=20, offset=0,
    ):
        rows = [
            record for record in self.turn_usage
            if (user_id is None or record.user_id == user_id)
            and (org_id is None or record.org_id == org_id)
        ]
        rows.sort(key=lambda record: record.created_at or _now(), reverse=True)
        return rows[offset:offset + limit], len(rows)

    async def summarize_turn_usage(self, *, user_id=None, org_id=None) -> TurnUsageSummary:
        rows = [
            record for record in self.turn_usage
            if (user_id is None or record.user_id == user_id)
            and (org_id is None or record.org_id == org_id)
        ]
        prompt = sum(record.prompt_tokens for record in rows)
        completion = sum(record.completion_tokens for record in rows)
        return TurnUsageSummary(
            turn_count=len(rows),
            prompt_tokens=prompt,
            cached_tokens=sum(record.cached_tokens for record in rows),
            completion_tokens=completion,
            total_tokens=prompt + completion,
            credits_consumed=round(sum(record.credits_consumed for record in rows), 2),
        )


class FakeSubscriptionRepo:
    """内存订阅读写"""

    def __init__(self) -> None:
        self.plans = {}
        self.subscriptions = {}

    async def list_plans(self):
        return list(self.plans.values())

    async def get_plan(self, plan_key):
        return self.plans.get(plan_key)

    async def get_active_subscription(self, subject_type, subject_id):
        sub = self.subscriptions.get((subject_type, subject_id))
        if sub and sub.status == SubscriptionStatus.ACTIVE:
            return sub
        return None

    async def save_subscription(self, subscription):
        self.subscriptions[(subscription.subject_type.value, subscription.subject_id)] = subscription

    async def list_active_subject_types(self, plan_key):
        return []


class FakeOrganizationRepo:
    """内存组织仓储"""

    def __init__(self) -> None:
        self.orgs = {}
        self.members = {}

    async def get_by_id(self, org_id):
        return self.orgs.get(org_id)

    async def get_member(self, org_id, user_id):
        return self.members.get((org_id, user_id))

    async def get_by_slug(self, slug):
        return None

    async def save(self, organization):
        self.orgs[organization.id] = organization

    async def add_member(self, member):
        self.members[(member.org_id, member.user_id)] = member


class FakeUserRepo:
    def __init__(self, user):
        self.user = user

    async def get_by_id(self, user_id):
        return self.user if self.user and self.user.id == user_id else None


class FakeSystemSettingRepo:
    def __init__(self) -> None:
        self.values = {}

    async def get_all(self):
        return dict(self.values)

    async def upsert_many(self, values, updated_by=None):
        self.values.update(values)


class FakeUow:
    """测试用工作单元"""

    def __init__(self, user=None) -> None:
        self.user = FakeUserRepo(user)
        self.credit = FakeCreditRepo()
        self.subscription = FakeSubscriptionRepo()
        self.organization = FakeOrganizationRepo()
        self.system_setting = FakeSystemSettingRepo()

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def commit(self):
        return None

    async def rollback(self):
        return None


def _plan(key: str, monthly: int, rate: int = 10) -> Plan:
    return Plan(
        key=key, name=key, scope="personal",
        entitlements={"credits.monthly": monthly, "credits.token_rate": rate},
    )


def _setup_personal(uow: FakeUow, monthly: int = 100) -> None:
    uow.subscription.plans["p1"] = _plan("p1", monthly)
    uow.subscription.subscriptions[("user", "u1")] = Subscription(
        subject_type=SubscriptionSubjectType.USER,
        subject_id="u1",
        plan_key="p1",
        status=SubscriptionStatus.ACTIVE,
        started_at=_now(),
        current_period_end=_now() + timedelta(days=30),
    )


@pytest.mark.asyncio
async def test_precheck_unavailable_when_chain_empty(monkeypatch):
    """无套餐、无积分、无组织套餐 → 阻断（49003）"""
    monkeypatch.setenv("CREDITS_ENABLED", "on")
    uow = FakeUow(User(id="u1", username="u1"))
    service = CreditService(uow_factory=lambda: uow)
    with pytest.raises(CreditsUnavailableError) as exc:
        await service.precheck("u1")
    assert exc.value.code == 49003


@pytest.mark.asyncio
async def test_precheck_and_consume_personal_plan(monkeypatch):
    """个人套餐：预检通过，按 token_rate 扣减并写流水"""
    monkeypatch.setenv("CREDITS_ENABLED", "on")
    uow = FakeUow(User(id="u1", username="u1"))
    _setup_personal(uow, monthly=100)
    service = CreditService(uow_factory=lambda: uow)

    await service.precheck("u1")
    consumed = await service.consume(
        "u1", prompt_tokens=200, completion_tokens=50, session_id="s1",
    )
    assert consumed == 25  # 250 tokens / 10
    grants = await uow.credit.list_grants("user", "u1")
    assert len(grants) == 1
    assert grants[0].consumed == 25
    assert grants[0].remaining == 75
    assert any(e.direction == CreditDirection.CONSUME and e.amount == -25 for e in uow.credit.ledger)


@pytest.mark.asyncio
async def test_consume_overflows_without_negative_balance(monkeypatch):
    """单轮超额：扣至 0，不产生负余额，下一轮预检耗尽（49002）"""
    monkeypatch.setenv("CREDITS_ENABLED", "on")
    uow = FakeUow(User(id="u1", username="u1"))
    _setup_personal(uow, monthly=10)
    service = CreditService(uow_factory=lambda: uow)

    consumed = await service.consume(
        "u1", prompt_tokens=500, completion_tokens=0, session_id="s1",
    )
    assert consumed == 10
    grants = await uow.credit.list_grants("user", "u1")
    assert grants[0].consumed == 10
    assert grants[0].remaining == 0
    assert any(e.reason == "overflow" for e in uow.credit.ledger)
    assert len(uow.credit.turn_usage) == 1
    assert uow.credit.turn_usage[0].credits_consumed == 10
    assert uow.credit.turn_usage[0].overflow_tokens > 0
    with pytest.raises(CreditsExhaustedError) as exc:
        await service.precheck("u1")
    assert exc.value.code == 49002


@pytest.mark.asyncio
async def test_organization_segment_consumed_before_personal(monkeypatch):
    """组织套餐优先于个人套餐消耗"""
    monkeypatch.setenv("CREDITS_ENABLED", "on")
    user = User(id="u1", username="u1", active_org_id="org1")
    uow = FakeUow(user)
    _setup_personal(uow, monthly=100)
    uow.subscription.plans["org_plan"] = _plan("org_plan", 50).model_copy(
        update={"scope": "organization"},
    )
    uow.subscription.subscriptions[("org", "org1")] = Subscription(
        subject_type=SubscriptionSubjectType.ORG,
        subject_id="org1",
        plan_key="org_plan",
        status=SubscriptionStatus.ACTIVE,
        started_at=_now(),
        current_period_end=_now() + timedelta(days=30),
    )
    uow.organization.orgs["org1"] = Organization(
        id="org1", slug="org1", name="Org1", owner_user_id="u1",
        status=OrganizationStatus.ACTIVE,
    )
    uow.organization.members[("org1", "u1")] = OrganizationMember(
        org_id="org1", user_id="u1", status=OrganizationMemberStatus.ACTIVE,
    )
    service = CreditService(uow_factory=lambda: uow)

    # 600 tokens：组织 50 积分覆盖 500 tokens，剩余 100 tokens → 个人 10 积分
    consumed = await service.consume(
        "u1", prompt_tokens=600, completion_tokens=0, session_id="s1",
    )
    assert consumed == 60
    org_grants = await uow.credit.list_grants("org", "org1")
    user_grants = await uow.credit.list_grants("user", "u1")
    assert sum(g.consumed for g in org_grants) == 50
    assert sum(g.consumed for g in user_grants) == 10


@pytest.mark.asyncio
async def test_consume_uses_model_credit_multiplier(monkeypatch):
    """模型配置中的积分消耗倍率优先于全局定价配置"""
    from app.domain.app_config.models.llm_model import LLMModel

    class FakeLLMModelRepo:
        def __init__(self, models):
            self.models = models

        async def get(self, model_id):
            return self.models.get(model_id)

    monkeypatch.setenv("CREDITS_ENABLED", "on")
    uow = FakeUow(User(id="u1", username="u1"))
    _setup_personal(uow, monthly=100)
    uow.llm_model = FakeLLMModelRepo({
        "m1": LLMModel(
            id="m1", display_name="Model 1", base_url="https://api.example.com/v1",
            model_name="m1", params={"credit_multiplier": 2},
        ),
    })
    service = CreditService(uow_factory=lambda: uow)

    consumed = await service.consume(
        "u1", prompt_tokens=250, completion_tokens=0,
        model_id="m1", session_id="s1",
    )
    assert consumed == 50  # 250 tokens * 2 / rate 10


@pytest.mark.asyncio
async def test_consume_decimal_credit_multiplier(monkeypatch):
    """模型倍率 0.2、1000 token、每积分 1000 token → 扣 0.2 积分"""
    from app.domain.app_config.models.llm_model import LLMModel

    monkeypatch.setenv("CREDITS_ENABLED", "on")
    uow = FakeUow(User(id="u1", username="u1"))
    uow.subscription.plans["p1"] = _plan("p1", 100, rate=1000)
    uow.subscription.subscriptions[("user", "u1")] = Subscription(
        subject_type=SubscriptionSubjectType.USER,
        subject_id="u1",
        plan_key="p1",
        status=SubscriptionStatus.ACTIVE,
        started_at=_now(),
        current_period_end=_now() + timedelta(days=30),
    )

    class FakeLLMModelRepo:
        async def get(self, model_id):
            if model_id != "m1":
                return None
            return LLMModel(
                id="m1", display_name="Model 1", base_url="https://api.example.com/v1",
                model_name="m1", params={"credit_multiplier": 0.2},
            )

    uow.llm_model = FakeLLMModelRepo()
    service = CreditService(uow_factory=lambda: uow)

    consumed = await service.consume(
        "u1", prompt_tokens=1000, completion_tokens=0,
        model_id="m1", session_id="s1",
    )
    assert consumed == 0.2
    grants = await uow.credit.list_grants("user", "u1")
    assert grants[0].consumed == 0.2
    assert grants[0].remaining == 99.8


@pytest.mark.asyncio
async def test_consume_model_cached_token_weight_overrides_global(monkeypatch):
    """模型 params.cached_token_weight 优先于全局权重，并落入 billable_tokens"""
    from app.domain.app_config.models.llm_model import LLMModel

    class FakeLLMModelRepo:
        def __init__(self, models):
            self.models = models

        async def get(self, model_id):
            return self.models.get(model_id)

    monkeypatch.setenv("CREDITS_ENABLED", "on")
    uow = FakeUow(User(id="u1", username="u1"))
    uow.subscription.plans["p1"] = _plan("p1", 100, rate=1000)
    uow.subscription.subscriptions[("user", "u1")] = Subscription(
        subject_type=SubscriptionSubjectType.USER,
        subject_id="u1",
        plan_key="p1",
        status=SubscriptionStatus.ACTIVE,
        started_at=_now(),
        current_period_end=_now() + timedelta(days=30),
    )
    uow.system_setting.values["credit_pricing"] = {
        "default_token_rate": 1000,
        "cached_token_weight": 1.0,
    }
    uow.llm_model = FakeLLMModelRepo({
        "m1": LLMModel(
            id="m1", display_name="Model 1", base_url="https://api.example.com/v1",
            model_name="m1", params={"cached_token_weight": 0.2},
        ),
    })
    service = CreditService(uow_factory=lambda: uow)

    consumed = await service.consume(
        "u1", prompt_tokens=1000, cached_tokens=500, completion_tokens=0,
        model_id="m1", session_id="s1",
    )

    assert consumed == 0.6  # (500 + 500 * 0.2) / 1000
    record = uow.credit.turn_usage[0]
    assert record.billable_tokens == 600.0
    assert record.cached_tokens == 500


@pytest.mark.asyncio
async def test_consume_falls_back_to_global_cached_token_weight(monkeypatch):
    """模型未配置或传入非法缓存权重时回落全局定价配置"""
    monkeypatch.setenv("CREDITS_ENABLED", "on")
    uow = FakeUow(User(id="u1", username="u1"))
    uow.subscription.plans["p1"] = _plan("p1", 100, rate=1000)
    uow.subscription.subscriptions[("user", "u1")] = Subscription(
        subject_type=SubscriptionSubjectType.USER,
        subject_id="u1",
        plan_key="p1",
        status=SubscriptionStatus.ACTIVE,
        started_at=_now(),
        current_period_end=_now() + timedelta(days=30),
    )
    uow.system_setting.values["credit_pricing"] = {
        "default_token_rate": 1000,
        "cached_token_weight": 0.5,
    }
    service = CreditService(uow_factory=lambda: uow)

    consumed = await service.consume(
        "u1", prompt_tokens=1000, cached_tokens=500, completion_tokens=0,
        session_id="s1",
    )
    assert consumed == 0.75  # (500 + 500 * 0.5) / 1000
    assert uow.credit.turn_usage[0].billable_tokens == 750.0

    consumed = await service.consume(
        "u1", prompt_tokens=1000, cached_tokens=500, completion_tokens=0,
        session_id="s1", cached_token_weight=2.0,
    )
    assert consumed == 0.75
    assert uow.credit.turn_usage[1].billable_tokens == 750.0


@pytest.mark.asyncio
async def test_consume_default_cached_weight_keeps_billable_sum(monkeypatch):
    """未配置模型与全局缓存权重时 billable_tokens 等于 prompt + completion"""
    monkeypatch.setenv("CREDITS_ENABLED", "on")
    uow = FakeUow(User(id="u1", username="u1"))
    uow.subscription.plans["p1"] = _plan("p1", 100, rate=1000)
    uow.subscription.subscriptions[("user", "u1")] = Subscription(
        subject_type=SubscriptionSubjectType.USER,
        subject_id="u1",
        plan_key="p1",
        status=SubscriptionStatus.ACTIVE,
        started_at=_now(),
        current_period_end=_now() + timedelta(days=30),
    )
    service = CreditService(uow_factory=lambda: uow)

    consumed = await service.consume(
        "u1", prompt_tokens=1000, cached_tokens=500, completion_tokens=100,
        session_id="s1",
    )

    assert consumed == 1.1
    assert uow.credit.turn_usage[0].billable_tokens == 1100.0


@pytest.mark.asyncio
async def test_switch_off_keeps_behavior_unchanged(monkeypatch):
    """CREDITS_ENABLED=off 时预检放行、不扣费；TURN_USAGE_ENABLED=off 时不写每轮明细"""
    monkeypatch.setenv("CREDITS_ENABLED", "off")
    monkeypatch.setenv("TURN_USAGE_ENABLED", "off")
    uow = FakeUow(User(id="u1", username="u1"))
    service = CreditService(uow_factory=lambda: uow)
    await service.precheck("u1")
    assert await service.consume("u1", prompt_tokens=100, completion_tokens=0) == 0
    assert uow.credit.ledger == []
    assert uow.credit.turn_usage == []


@pytest.mark.asyncio
async def test_credits_enabled_by_default(monkeypatch):
    """CREDITS_ENABLED 缺省开启：有额度时预检通过并按倍率扣减"""
    monkeypatch.delenv("CREDITS_ENABLED", raising=False)
    uow = FakeUow(User(id="u1", username="u1"))
    _setup_personal(uow, monthly=100)
    service = CreditService(uow_factory=lambda: uow)

    await service.precheck("u1")
    assert await service.consume(
        "u1", prompt_tokens=200, completion_tokens=50, session_id="s1",
    ) == 25
    grants = await uow.credit.list_grants("user", "u1")
    assert grants[0].consumed == 25


@pytest.mark.asyncio
async def test_turn_usage_recorded_when_credits_disabled(monkeypatch):
    """积分计费关闭时仍默认记录每轮 token 明细（不产生扣费流水）"""
    monkeypatch.setenv("CREDITS_ENABLED", "off")
    monkeypatch.delenv("TURN_USAGE_ENABLED", raising=False)
    user = User(id="u1", username="u1", active_org_id="org1")
    uow = FakeUow(user)
    uow.organization.orgs["org1"] = Organization(
        id="org1", slug="org1", name="Org1", owner_user_id="u1",
        status=OrganizationStatus.ACTIVE,
    )
    uow.organization.members[("org1", "u1")] = OrganizationMember(
        org_id="org1", user_id="u1", status=OrganizationMemberStatus.ACTIVE,
    )
    service = CreditService(uow_factory=lambda: uow)

    assert await service.consume(
        "u1", prompt_tokens=300, cached_tokens=100, completion_tokens=50,
        session_id="s1", request_count=2,
    ) == 0
    assert uow.credit.ledger == []
    assert len(uow.credit.turn_usage) == 1
    record = uow.credit.turn_usage[0]
    assert record.org_id == "org1"
    assert record.prompt_tokens == 300
    assert record.cached_tokens == 100
    assert record.completion_tokens == 50
    assert record.request_count == 2
    assert record.credits_consumed == 0
    assert record.billing_detail == []


@pytest.mark.asyncio
async def test_signup_grant_defaults_and_switch_off(monkeypatch):
    """注册赠送：默认种子计划 2000 积分 / 30 天；开关关闭不发放"""
    monkeypatch.setenv("CREDITS_SIGNUP_GIFT_ENABLED", "on")
    uow = FakeUow(User(id="u1", username="u1"))
    uow.subscription.plans["signup_gift"] = Plan(
        key="signup_gift", name="Signup Gift", scope="personal", is_public=False,
        entitlements={"credits.signup_grant": 2000, "credits.signup_valid_days": 30},
    )
    grant_service = SubscriptionGrantService(uow_factory=lambda: uow)
    await grant_service.grant_signup("u1")
    grants = await uow.credit.list_grants("user", "u1")
    assert len(grants) == 1
    assert grants[0].amount == 2000
    assert grants[0].source == CreditSourceType.SIGNUP_GRANT
    assert (grants[0].period_end - grants[0].period_start).days == 30

    monkeypatch.delenv("CREDITS_SIGNUP_GIFT_ENABLED", raising=False)
    uow_off = FakeUow(User(id="u2", username="u2"))
    uow_off.subscription.plans["signup_gift"] = uow.subscription.plans["signup_gift"]
    off_service = SubscriptionGrantService(uow_factory=lambda: uow_off)
    await off_service.grant_signup("u2")
    assert await uow_off.credit.list_grants("user", "u2") == []


class _FakeLLMModelRepo:
    """内存模型仓库（仅 get）"""

    def __init__(self, models):
        self.models = models

    async def get(self, model_id):
        return self.models.get(model_id)


@pytest.mark.asyncio
async def test_free_model_skips_precheck_and_records_zero_credit(monkeypatch):
    """倍率 0 的免费模型：无额度也可预检通过，结算 0 积分并记录 token 明细"""
    from app.domain.app_config.models.llm_model import LLMModel

    monkeypatch.setenv("CREDITS_ENABLED", "on")
    uow = FakeUow(User(id="u1", username="u1"))
    uow.llm_model = _FakeLLMModelRepo({
        "m_free": LLMModel(
            id="m_free", display_name="Free Model",
            base_url="https://api.example.com/v1", model_name="free",
            params={"credit_multiplier": 0},
        ),
        "m_paid": LLMModel(
            id="m_paid", display_name="Paid Model",
            base_url="https://api.example.com/v1", model_name="paid",
            params={"credit_multiplier": 1},
        ),
    })
    service = CreditService(uow_factory=lambda: uow)

    with pytest.raises(CreditsUnavailableError):
        await service.precheck("u1", model_id="m_paid")
    await service.precheck("u1", model_id="m_free", model_multiplier=0)

    consumed = await service.consume(
        "u1", prompt_tokens=1000, cached_tokens=200, completion_tokens=200,
        model_id="m_free", session_id="s1", model_multiplier=0,
    )
    assert consumed == 0
    assert uow.credit.ledger == []
    assert len(uow.credit.turn_usage) == 1
    record = uow.credit.turn_usage[0]
    assert record.credit_multiplier == 0
    assert record.credits_consumed == 0
    assert record.total_tokens == 1200
    assert record.request_count == 1
    assert record.billing_detail == []

    usage = await service.list_usage("u1")
    assert usage["summary"]["turn_count"] == 1
    assert usage["summary"]["total_tokens"] == 1200
    assert usage["summary"]["credits_consumed"] == 0
    assert usage["items"][0]["model_name"] == "Free Model"
    assert usage["items"][0]["request_count"] == 1


@pytest.mark.asyncio
async def test_turn_usage_records_org_and_billing_detail(monkeypatch):
    """每轮明细记录活跃组织与分段扣减明细，并支持用户/组织维度实时汇总"""
    monkeypatch.setenv("CREDITS_ENABLED", "on")
    user = User(id="u1", username="u1", active_org_id="org1")
    uow = FakeUow(user)
    _setup_personal(uow, monthly=100)
    uow.subscription.plans["org_plan"] = _plan("org_plan", 50).model_copy(
        update={"scope": "organization"},
    )
    uow.subscription.subscriptions[("org", "org1")] = Subscription(
        subject_type=SubscriptionSubjectType.ORG,
        subject_id="org1",
        plan_key="org_plan",
        status=SubscriptionStatus.ACTIVE,
        started_at=_now(),
        current_period_end=_now() + timedelta(days=30),
    )
    uow.organization.orgs["org1"] = Organization(
        id="org1", slug="org1", name="Org1", owner_user_id="u1",
        status=OrganizationStatus.ACTIVE,
    )
    uow.organization.members[("org1", "u1")] = OrganizationMember(
        org_id="org1", user_id="u1", status=OrganizationMemberStatus.ACTIVE,
    )
    service = CreditService(uow_factory=lambda: uow)

    await service.consume("u1", prompt_tokens=600, completion_tokens=0, session_id="s1")

    record = uow.credit.turn_usage[0]
    assert record.org_id == "org1"
    assert record.credits_consumed == 60
    assert [(d.segment, d.owner_type, d.credits) for d in record.billing_detail] == [
        ("organization", "org", 50),
        ("personal", "user", 10),
    ]
    org_usage = await service.admin_usage("org", "org1")
    assert org_usage["summary"]["turn_count"] == 1
    assert org_usage["summary"]["total_tokens"] == 600
    assert org_usage["summary"]["credits_consumed"] == 60
    user_usage = await service.admin_usage("user", "u1")
    assert user_usage["total"] == 1
    assert user_usage["items"][0]["org_id"] == "org1"

    # 组织套餐消耗既写组织账本，也为成员写一笔本人视角的消耗流水
    user_ledger = await service.list_ledger("u1")
    user_consume_amounts = sorted(
        -item["amount"] for item in user_ledger["items"]
        if item["reason"] == "chat_consume"
    )
    assert user_consume_amounts == [10, 50]
    assert any(
        entry.owner_type == "org" and entry.owner_id == "org1"
        and entry.reason == "chat_consume" and entry.amount == -50
        for entry in uow.credit.ledger
    )


@pytest.mark.asyncio
async def test_recharge_credits_creates_permanent_grant_and_ledger():
    """充值积分：永久积分批次入账并写 recharge 流水，非法金额拒绝"""
    uow = FakeUow(User(id="u1", username="u1"))
    service = CreditService(uow_factory=lambda: uow)

    result = await service.recharge_credits("u1", 50.5, payment_channel="alipay")
    assert result["amount"] == 50.5
    assert result["balance_after"] == 50.5
    assert result["payment_channel"] == "alipay"
    assert result["status"] == "completed"
    grants = await uow.credit.list_grants("user", "u1")
    assert len(grants) == 1
    assert grants[0].source == CreditSourceType.RECHARGE
    assert grants[0].period_end is None
    assert any(
        entry.reason == "recharge"
        and entry.direction == CreditDirection.GRANT
        and entry.amount == 50.5
        for entry in uow.credit.ledger
    )
    with pytest.raises(BadRequestError):
        await service.recharge_credits("u1", 0)


@pytest.mark.asyncio
async def test_upgrade_plan_switches_subscription_and_replaces_cycle_grant(monkeypatch):
    """升级套餐：切换订阅、旧周期额度过期、新周期额度发放，并拒绝同档/降级/非公开"""
    monkeypatch.setenv("CREDITS_ENABLED", "on")
    uow = FakeUow(User(id="u1", username="u1"))
    uow.subscription.plans["p1"] = _plan("p1", 100).model_copy(update={"rank": 1})
    uow.subscription.plans["p2"] = _plan("p2", 300).model_copy(update={"rank": 2})
    uow.subscription.plans["hidden"] = _plan("hidden", 500).model_copy(
        update={"rank": 3, "is_public": False},
    )
    uow.subscription.subscriptions[("user", "u1")] = Subscription(
        subject_type=SubscriptionSubjectType.USER,
        subject_id="u1",
        plan_key="p1",
        status=SubscriptionStatus.ACTIVE,
        started_at=_now(),
        current_period_end=_now() + timedelta(days=30),
    )
    service = CreditService(uow_factory=lambda: uow)
    await service.precheck("u1")  # 触发旧计划周期额度自愈发放

    result = await service.upgrade_plan("u1", "p2")
    assert result["plan_key"] == "p2"
    assert result["plan_name"] == "p2"
    active = await uow.subscription.get_active_subscription("user", "u1")
    assert active is not None and active.plan_key == "p2"
    grants = await uow.credit.list_grants("user", "u1")
    active_cycles = [
        grant for grant in grants
        if grant.source == CreditSourceType.PLAN_CYCLE
        and grant.status == CreditGrantStatus.ACTIVE
    ]
    assert len(active_cycles) == 1
    assert active_cycles[0].plan_key == "p2"
    assert active_cycles[0].amount == 300
    assert any(entry.reason == "period_expire" for entry in uow.credit.ledger)

    with pytest.raises(BadRequestError):
        await service.upgrade_plan("u1", "p2")
    with pytest.raises(BadRequestError):
        await service.upgrade_plan("u1", "p1")
    with pytest.raises(BadRequestError):
        await service.upgrade_plan("u1", "hidden")


@pytest.mark.asyncio
@pytest.mark.parametrize("role", [UserRole.SUPER_ADMIN, UserRole.ADMIN])
async def test_privileged_roles_are_exempt_from_plan_quota(monkeypatch, role):
    """超管/平台管理员无套餐可对话、不扣积分、摘要标记豁免"""
    monkeypatch.setenv("CREDITS_ENABLED", "on")
    user = User(id="u1", username="ops", role=role)
    uow = FakeUow(user)
    service = CreditService(uow_factory=lambda: uow)

    await service.precheck("u1")  # 无套餐也不阻断
    assert await service.consume(
        "u1", prompt_tokens=500, completion_tokens=100, session_id="s1",
    ) == 0
    assert uow.credit.ledger == []
    assert len(uow.credit.turn_usage) == 1
    assert uow.credit.turn_usage[0].credits_consumed == 0
    assert uow.credit.turn_usage[0].billing_detail == []

    summary = await service.summary("u1")
    assert summary["plan_exempt"] is True
    assert summary["can_chat"] is True
    assert summary["block_reason"] is None


@pytest.mark.asyncio
async def test_privileged_role_consume_does_not_touch_existing_grants(monkeypatch):
    """豁免角色已有套餐也不扣减周期额度"""
    monkeypatch.setenv("CREDITS_ENABLED", "on")
    user = User(id="u1", username="root", role=UserRole.SUPER_ADMIN)
    uow = FakeUow(user)
    _setup_personal(uow, monthly=100)
    sub = await uow.subscription.get_active_subscription("user", "u1")
    plan = await uow.subscription.get_plan("p1")
    await SubscriptionGrantService(lambda: uow).ensure_cycle_grant(
        uow, "user", "u1", sub, plan,
    )
    service = CreditService(uow_factory=lambda: uow)

    consumed = await service.consume(
        "u1", prompt_tokens=500, completion_tokens=0, session_id="s1",
    )

    assert consumed == 0
    grants = await uow.credit.list_grants("user", "u1")
    assert grants[0].consumed == 0
    assert grants[0].remaining == 100
    assert not any(
        entry.direction == CreditDirection.CONSUME
        for entry in uow.credit.ledger
    )


@pytest.mark.asyncio
async def test_regular_user_is_still_subject_to_plan_quota(monkeypatch):
    """普通用户不豁免：无套餐预检仍阻断，摘要标记非豁免"""
    monkeypatch.setenv("CREDITS_ENABLED", "on")
    user = User(id="u1", username="alice", role=UserRole.USER)
    uow = FakeUow(user)
    service = CreditService(uow_factory=lambda: uow)

    with pytest.raises(CreditsUnavailableError):
        await service.precheck("u1")

    summary = await service.summary("u1")
    assert summary["plan_exempt"] is False
    assert summary["can_chat"] is False
    assert summary["block_reason"] == "no_credit"


@pytest.mark.asyncio
async def test_resolve_chain_missing_user_returns_empty_context(monkeypatch):
    """用户不存在时链解析返回空链上下文，不触达额度仓储"""
    monkeypatch.setenv("CREDITS_ENABLED", "on")
    uow = FakeUow(None)
    service = CreditService(uow_factory=lambda: uow)

    context = await service._resolve_chain(uow, "ghost")

    assert context.segments == []
    assert context.subscription_active is False
    assert context.effective_until is None
    assert context.org_id is None


@pytest.mark.asyncio
async def test_resolve_chain_lazily_expires_due_grants_with_ledger(monkeypatch):
    """到期授予在链解析时惰性置过期并写 expire 流水，不再计入可用链"""
    monkeypatch.setenv("CREDITS_ENABLED", "on")
    uow = FakeUow(User(id="u1", username="u1"))
    uow.credit.grants["g-exp"] = CreditGrant(
        id="g-exp",
        owner_type="user",
        owner_id="u1",
        source=CreditSourceType.PLAN_CYCLE,
        plan_key="p-old",
        amount=10,
        consumed=2,
        period_start=_now() - timedelta(days=30),
        period_end=_now() - timedelta(days=1),
    )
    service = CreditService(uow_factory=lambda: uow)

    context = await service._resolve_chain(uow, "u1")

    grant = uow.credit.grants["g-exp"]
    assert grant.status == CreditGrantStatus.EXPIRED
    assert context.segments == []
    expire_ledgers = [e for e in uow.credit.ledger if e.direction == CreditDirection.EXPIRE]
    assert len(expire_ledgers) == 1
    assert expire_ledgers[0].amount == -8


@pytest.mark.asyncio
async def test_consume_grant_write_failure_skips_detail_and_ledger(monkeypatch):
    """grant 扣减返回失败时跳过明细与消费流水（保留已消耗 token 计数语义）"""
    monkeypatch.setenv("CREDITS_ENABLED", "on")
    uow = FakeUow(User(id="u1", username="u1"))
    _setup_personal(uow, monthly=100)
    service = CreditService(uow_factory=lambda: uow)

    async def _deny_consume(grant_id, amount):
        return False

    uow.credit.consume_grant = _deny_consume

    consumed = await service.consume(
        "u1", prompt_tokens=200, completion_tokens=0, session_id="s1",
    )

    assert consumed == 0
    assert not any(e.direction == CreditDirection.CONSUME for e in uow.credit.ledger)
    assert len(uow.credit.turn_usage) == 1
    assert uow.credit.turn_usage[0].billing_detail == []


@pytest.mark.asyncio
async def test_consume_invalid_explicit_multiplier_falls_back_to_config(monkeypatch):
    """显式传入非法倍率（负数）时回落到模型配置倍率，计费结果不变"""
    from app.domain.app_config.models.llm_model import LLMModel

    class FakeLLMModelRepo:
        async def get(self, model_id):
            if model_id != "m1":
                return None
            return LLMModel(
                id="m1", display_name="Model 1", base_url="https://api.example.com/v1",
                model_name="m1", params={"credit_multiplier": 2},
            )

    monkeypatch.setenv("CREDITS_ENABLED", "on")
    uow = FakeUow(User(id="u1", username="u1"))
    _setup_personal(uow, monthly=100)
    uow.llm_model = FakeLLMModelRepo()
    service = CreditService(uow_factory=lambda: uow)

    consumed = await service.consume(
        "u1", prompt_tokens=250, completion_tokens=0, model_id="m1",
        model_multiplier=-1.0, session_id="s1",
    )

    assert consumed == 50  # 回落到配置倍率 2 → 250 * 2 / 10


@pytest.mark.asyncio
async def test_consume_records_every_settlement_without_implicit_dedup(monkeypatch):
    """重复结算每次均按链扣减并写独立明细与流水（无隐式去重）"""
    monkeypatch.setenv("CREDITS_ENABLED", "on")
    uow = FakeUow(User(id="u1", username="u1"))
    _setup_personal(uow, monthly=100)
    service = CreditService(uow_factory=lambda: uow)

    first = await service.consume(
        "u1", prompt_tokens=100, completion_tokens=0, session_id="s1",
    )
    second = await service.consume(
        "u1", prompt_tokens=100, completion_tokens=0, session_id="s1",
    )

    assert first == 10 and second == 10
    grant = (await uow.credit.list_grants("user", "u1"))[0]
    assert grant.consumed == 20
    consume_ledgers = [e for e in uow.credit.ledger if e.direction == CreditDirection.CONSUME]
    assert len(consume_ledgers) == 2
    assert len(uow.credit.turn_usage) == 2


@pytest.mark.asyncio
async def test_consume_ledger_failure_propagates_and_preserves_uow_boundary(monkeypatch):
    """落账异常向上抛出，由 UoW 上下文以异常退出并触发回滚（不吞错）"""
    monkeypatch.setenv("CREDITS_ENABLED", "on")

    class TrackingUow(FakeUow):
        def __init__(self, user=None):
            super().__init__(user)
            self.exit_exc_types = []
            self.rollbacks = 0

        async def __aexit__(self, exc_type, exc, tb):
            self.exit_exc_types.append(exc_type)
            await self.rollback()
            return False

        async def rollback(self):
            self.rollbacks += 1

    uow = TrackingUow(User(id="u1", username="u1"))
    _setup_personal(uow, monthly=100)
    service = CreditService(uow_factory=lambda: uow)

    async def _boom(entry):
        raise RuntimeError("ledger write failed")

    uow.credit.append_ledger = _boom

    with pytest.raises(RuntimeError, match="ledger write failed"):
        await service.consume(
            "u1", prompt_tokens=100, completion_tokens=0, session_id="s1",
        )

    assert uow.exit_exc_types == [RuntimeError]
    assert uow.rollbacks == 1
