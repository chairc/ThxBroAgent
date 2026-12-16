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

"""PlannerReActFlow 轮次基线经领域端口读写 Redis 的回归测试。"""
from types import SimpleNamespace

import pytest

import app.domain.ports.runtime.providers as providers
from app.domain.agents.orchestration.planner_react_flow import PlannerReActFlow


class _FakeRedisClient:
    """最小 Redis 客户端替身(get/set)"""

    def __init__(self) -> None:
        self.data: dict = {}

    async def set(self, key: str, value: str, ex: int | None = None) -> None:
        self.data[key] = value

    async def get(self, key: str):
        return self.data.get(key)


class _FakeSandbox:
    """返回固定沙箱时间的沙箱替身"""

    async def exec_command(self, *args, **kwargs):
        return SimpleNamespace(success=True, data={"output": "1700000000"})


def _new_flow(session_id: str = "s1") -> PlannerReActFlow:
    """绕过重型构造函数，仅注入方法所需属性"""
    flow = object.__new__(PlannerReActFlow)
    flow._session_id = session_id
    flow._sandbox = _FakeSandbox()
    flow._round_scope_ts = None
    return flow


@pytest.mark.asyncio
async def test_round_scope_read_write_via_provider(monkeypatch) -> None:
    """注册了提供者时，轮次基线写入并可读回"""
    client = _FakeRedisClient()
    monkeypatch.setattr(
        providers, "_providers",
        SimpleNamespace(get_redis=lambda: SimpleNamespace(client=client)),
    )
    flow = _new_flow()

    await flow._mark_round_start()
    assert client.data == {flow._round_scope_key(): "1700000000.0"}

    flow._round_scope_ts = None
    assert await flow._read_round_scope_ts() == 1700000000.0


@pytest.mark.asyncio
async def test_round_scope_falls_back_when_provider_missing(monkeypatch) -> None:
    """提供者未注册时使用进程内基线，不抛异常"""
    monkeypatch.setattr(providers, "_providers", None)
    flow = _new_flow()
    flow._round_scope_ts = 123.0

    await flow._mark_round_start()
    assert flow._round_scope_ts == 1700000000.0
    assert await flow._read_round_scope_ts() == 1700000000.0
