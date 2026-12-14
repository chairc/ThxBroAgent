# -*- coding: utf-8 -*-
"""有效权益解析纯函数测试。"""
from app.domain.subscription.models.plan import Plan
from app.domain.subscription.services.entitlement_resolver import resolve_effective_plan


def _plan(key: str, storage: int) -> Plan:
    """构造计划

    Args:
        key: 计划标识
        storage: 存储配额
    """
    return Plan(key=key, name=key, entitlements={"storage.bytes": storage})


def test_organization_plan_wins_over_user_and_default():
    """组织订阅优先级最高"""
    plan_key, source, values = resolve_effective_plan(
        _plan("free", 1), _plan("pro", 2), _plan("max", 3),
    )
    assert (plan_key, source, values["storage.bytes"]) == ("max", "org", 3)


def test_user_plan_wins_over_default():
    """无组织订阅时用户订阅优先于默认计划"""
    plan_key, source, values = resolve_effective_plan(
        _plan("free", 1), _plan("pro", 2), None,
    )
    assert (plan_key, source, values["storage.bytes"]) == ("pro", "user", 2)


def test_default_plan_is_used_when_no_subscription():
    """无任何订阅时回落到默认计划"""
    plan_key, source, values = resolve_effective_plan(_plan("free", 1), None, None)
    assert (plan_key, source, values["storage.bytes"]) == ("free", "default", 1)


def test_no_plan_returns_empty_entitlements():
    """计划表为空时返回 none 与空权益"""
    plan_key, source, values = resolve_effective_plan(None, None, None)
    assert (plan_key, source, values) == (None, "none", {})
