#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""MetricsPersister 经领域运行期能力提供者获取 Redis 的回归测试。"""
from types import SimpleNamespace

import pytest

import app.domain.ports.runtime.providers as providers
from app.domain.observability.metrics.persister import MetricsPersister


class _FakeRedisClient:
    """最小 Redis 客户端替身(仅覆盖指标持久化用到的方法)"""

    def __init__(self) -> None:
        self.hashes: dict = {}
        self.sets: dict = {}
        self.expires: dict = {}

    async def hset(self, key: str, mapping: dict) -> None:
        self.hashes.setdefault(key, {}).update(mapping)

    async def expire(self, key: str, ttl: int) -> None:
        self.expires[key] = ttl

    async def sadd(self, key: str, member: str) -> None:
        self.sets.setdefault(key, set()).add(member)


@pytest.mark.asyncio
async def test_persist_uses_registered_provider(monkeypatch) -> None:
    """提供者已注册时写入 hash 与索引集合"""
    client = _FakeRedisClient()
    monkeypatch.setattr(
        providers, "_providers",
        SimpleNamespace(get_redis=lambda: SimpleNamespace(client=client)),
    )

    persisted = await MetricsPersister().persist("s1", {"total": 1}, "control")

    assert persisted is True
    assert client.sets
    assert client.hashes


@pytest.mark.asyncio
async def test_persist_degrades_without_provider(monkeypatch) -> None:
    """提供者未注册时降级为不持久化，且不抛异常"""
    monkeypatch.setattr(providers, "_providers", None)

    persisted = await MetricsPersister().persist("s1", {"total": 1})

    assert persisted is False
