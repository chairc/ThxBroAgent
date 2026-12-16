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

"""领域异常与工具失败文案回归测试。"""
from types import SimpleNamespace

import pytest

import app.domain.agents.tools.a2a as a2a_module
from app.application.errors import exceptions as application_errors
from app.domain.agents.errors import AgentServiceError, ToolNotFoundError
from app.domain.agents.tools.mcp import MCPClientManager
from app.domain.errors import DomainError, NotFoundError, ServerRequestsError, ValidationError


class _FakeAsyncClient:
    """httpx.AsyncClient 的最小异步上下文替身"""

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc_info) -> bool:
        return False


def test_domain_error_str_returns_message() -> None:
    """str(e) 必须返回用户可读原因(修掉应用层异常空串导致文案丢失)"""
    error = ToolNotFoundError("服务器解析MCP工具不存在: x")

    assert str(error) == "服务器解析MCP工具不存在: x"
    assert error.status_code == 404
    assert isinstance(error, DomainError)


@pytest.mark.parametrize(
    ("error_cls", "expected_code"),
    [
        (NotFoundError, 404),
        (ValidationError, 422),
        (ServerRequestsError, 500),
    ],
)
def test_generic_domain_errors_keep_http_mapping(error_cls: type, expected_code: int) -> None:
    """通用异常下沉领域层后，错误码与用户文案与现状一致"""
    error = error_cls("demo failure")

    assert isinstance(error, DomainError)
    assert error.code == expected_code
    assert error.status_code == expected_code
    assert str(error) == "demo failure"


def test_application_errors_reexport_domain_classes() -> None:
    """应用层异常入口继续导出同一类对象，调用方 import 与捕获语义不变"""
    assert application_errors.NotFoundError is NotFoundError
    assert application_errors.ValidationError is ValidationError
    assert application_errors.ServerRequestsError is ServerRequestsError


@pytest.mark.asyncio
async def test_a2a_initialize_failure_raises_agent_service_error(monkeypatch) -> None:
    """A2A 初始化失败抛领域异常，不再引用应用层异常类"""
    monkeypatch.setattr(
        a2a_module.httpx, "AsyncClient", lambda **kwargs: _FakeAsyncClient(),
    )
    manager = a2a_module.A2AClientManager(
        a2a_config=SimpleNamespace(a2a_servers=[]),
    )

    async def _boom(*args, **kwargs):
        raise RuntimeError("network down")

    monkeypatch.setattr(manager, "_get_a2a_agent_cards", _boom)

    with pytest.raises(AgentServiceError) as exc_info:
        await manager.initialize()

    assert str(exc_info.value) == "A2A客户端管理器加载失败: network down"


@pytest.mark.asyncio
async def test_mcp_unknown_tool_result_keeps_reason() -> None:
    """MCP 工具名解析失败时失败结果保留具体原因"""
    manager = MCPClientManager(
        mcp_config=SimpleNamespace(mcpServers={"demo": object()}),
    )

    result = await manager.invoke("missing_tool", {})

    assert result.success is False
    assert "服务器解析MCP工具不存在: missing_tool" in result.message
