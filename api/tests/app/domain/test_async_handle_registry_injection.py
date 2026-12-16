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

"""异步工具句柄注册表改为组合根注入后的回归测试。"""
from types import SimpleNamespace

import app.domain.ports.runtime.providers as providers
from app.domain.agents.runtime.agent_task_runner import AgentTaskRunner


def _new_runner(session_id: str = "s1") -> AgentTaskRunner:
    """绕过重型构造函数，仅注入方法所需属性"""
    runner = object.__new__(AgentTaskRunner)
    runner._session_id = session_id
    return runner


def test_registry_built_from_injected_factory() -> None:
    """开关开启且注入工厂时使用工厂返回值"""
    sentinel = object()
    runner = _new_runner()

    registry = runner._build_async_handle_registry(
        SimpleNamespace(async_tool_enabled=True), object(), lambda: sentinel,
    )

    assert registry is sentinel


def test_registry_none_when_disabled_or_missing() -> None:
    """开关关闭、回调管理器缺失、工厂未注入时均降级为 None"""
    sentinel = object()
    runner = _new_runner()

    assert runner._build_async_handle_registry(
        SimpleNamespace(async_tool_enabled=False), object(), lambda: sentinel,
    ) is None
    assert runner._build_async_handle_registry(
        SimpleNamespace(async_tool_enabled=True), None, lambda: sentinel,
    ) is None
    assert runner._build_async_handle_registry(
        SimpleNamespace(async_tool_enabled=True), object(), None,
    ) is None


def test_registry_none_when_factory_raises() -> None:
    """工厂构建失败时静默降级，不阻塞任务"""
    runner = _new_runner()

    def _boom():
        raise RuntimeError("redis down")

    assert runner._build_async_handle_registry(
        SimpleNamespace(async_tool_enabled=True), object(), _boom,
    ) is None


def test_provider_accessor_uses_registered_factory(monkeypatch) -> None:
    """组合根注册的工厂经端口访问器暴露"""
    monkeypatch.setattr(
        providers, "_providers",
        SimpleNamespace(create_async_handle_registry=lambda: "registry"),
    )

    assert providers.create_async_handle_registry() == "registry"
