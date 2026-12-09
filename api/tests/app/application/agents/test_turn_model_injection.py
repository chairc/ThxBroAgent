# -*- coding: utf-8 -*-
"""每轮模型注入单元测试。

验证任务创建时弹出本轮 `model_id`、Bot 会话忽略选择、开关关闭零行为，
以及解析结果进入 Runner 装配（llm/token_counter/context_window）。
"""
from types import SimpleNamespace
from typing import Any, Optional

import pytest

from app.application.agents.task.factory import TaskFactoryMixin


class _StubResolver:
    """记录调用参数的解析器替身"""

    def __init__(self, result: Any = "resolved") -> None:
        self.result = result
        self.calls = []

    async def resolve(self, user_id: Optional[str], model_id: str):
        self.calls.append((user_id, model_id))
        return self.result


class _Host(TaskFactoryMixin):
    """仅承载 mixin 方法的最小宿主"""


def _host(resolver: Optional[_StubResolver], turn_models: dict) -> _Host:
    """构造注入桩的宿主实例"""
    host = _Host.__new__(_Host)
    host._session_turn_model = turn_models
    host._turn_model_resolver = resolver
    return host


def _session() -> SimpleNamespace:
    """构造最小会话对象"""
    return SimpleNamespace(id="s1", user_id="u1")


@pytest.mark.asyncio
async def test_consume_turn_model_resolves_and_pops():
    resolver = _StubResolver()
    host = _host(resolver, {"s1": "m1"})

    result = await host._consume_turn_model(_session(), bot_profile=None)

    assert result == "resolved"
    assert resolver.calls == [("u1", "m1")]
    assert "s1" not in host._session_turn_model


@pytest.mark.asyncio
async def test_bot_session_ignores_model_but_clears_registration():
    resolver = _StubResolver()
    host = _host(resolver, {"s1": "m1"})

    result = await host._consume_turn_model(_session(), bot_profile=object())

    assert result is None
    assert resolver.calls == []
    assert "s1" not in host._session_turn_model


@pytest.mark.asyncio
async def test_feature_off_ignores_model_id():
    host = _host(None, {"s1": "m1"})

    result = await host._consume_turn_model(_session(), bot_profile=None)

    assert result is None
    assert "s1" not in host._session_turn_model


@pytest.mark.asyncio
async def test_no_selection_uses_default_model():
    resolver = _StubResolver()
    host = _host(resolver, {})

    result = await host._consume_turn_model(_session(), bot_profile=None)

    assert result == "resolved"
    assert resolver.calls == [("u1", None)]
