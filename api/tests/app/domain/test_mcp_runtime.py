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

"""MCP 工具与连接生命周期拆分后的特征测试。

覆盖 MCPTool 工具 schema 摘要、后端分发、重复轮询与非查询失败提示，
MCPClientManager 访问器/幂等清理，以及连接注册表辅助与连接 owner 指纹。
"""
import pytest

from app.domain.agents.models.tool_result import ToolResult
from app.domain.agents.tools.mcp import (
    MCPClientManager,
    MCPTool,
    _server_tool_prefix,
)
from app.domain.agents.tools.mcp_runtime.connection_owner import _token_fingerprint
from app.domain.agents.tools.mcp_runtime.registry import MCPConnectionRegistry


class _FakeExitStack:
    def __init__(self):
        self.closed = 0

    async def aclose(self):
        self.closed += 1


@pytest.mark.asyncio
async def test_client_manager_accessors_and_idempotent_cleanup(monkeypatch):
    """管理器访问器返回副本；cleanup 关闭上下文并清空缓存且幂等"""
    manager = MCPClientManager()
    manager._initialized = True
    manager._clients = {"svc": object()}
    manager._tools = {"svc": []}
    manager._last_init_failures = {"svc": "不可达"}
    manager._last_init_causes = {"svc": "unreachable"}
    stack = _FakeExitStack()
    manager._exit_stack = stack
    drained = []

    async def _drain(max_rounds=3):
        drained.append(1)

    manager._drain_leaked_cancellations = _drain

    failures = manager.get_last_init_failures()
    failures["svc"] = "篡改"
    assert manager.get_last_init_failures() == {"svc": "不可达"}
    assert manager.get_last_init_cause("svc") == "unreachable"
    assert manager.get_last_init_cause("missing") is None
    assert manager.get_active_servers() == ["svc"]

    await manager.cleanup()
    assert stack.closed == 1
    assert manager._clients == {}
    assert manager._tools == {}
    assert manager._initialized is False
    assert drained == [1]

    await manager.cleanup()
    assert stack.closed == 1


@pytest.mark.asyncio
async def test_mcp_tool_schema_summary_and_lookup():
    """工具 schema 列表、摘要（剥离来源后缀）与 has_tool 查询保持"""
    tool = MCPTool()
    tool._tools = [
        {
            "type": "function",
            "function": {
                "name": "mcp_svc_query",
                "description": "查询订单 [来源: svc]",
            },
        },
        {
            "type": "function",
            "function": {"name": "mcp_svc_export", "description": "导出订单"},
        },
    ]

    assert tool.get_tools() == tool._tools
    assert tool.has_tool("mcp_svc_query") is True
    assert tool.has_tool("missing") is False
    summary = tool.get_tools_summary()
    assert "mcp_svc_query: 查询订单" in summary
    assert "[来源:" not in summary

    empty = MCPTool()
    assert empty.get_tools_summary() == ""


@pytest.mark.asyncio
async def test_mcp_tool_invoke_backend_dispatches_manager_and_pool():
    """统一后端分发：任务级走管理器；池级按服务前缀剥离工具名；未知服务失败"""
    tool = MCPTool()
    recorded = []

    async def manager_invoke(tool_name, arguments):
        recorded.append(("manager", tool_name, arguments))
        return ToolResult(success=True, message="manager-ok")

    tool._manager = type("M", (), {"invoke": staticmethod(manager_invoke)})()
    assert tool._pool is None
    result = await tool._invoke_backend("mcp_a_query", {"q": 1})
    assert result.success and result.message == "manager-ok"
    assert recorded == [("manager", "mcp_a_query", {"q": 1})]

    class _Pool:
        async def call(self, server_name, bare_name, arguments, user_id=None):
            recorded.append(("pool", server_name, bare_name, arguments, user_id))
            return ToolResult(success=True, message="pool-ok")

    tool._pool = _Pool()
    tool._user_id = "u1"
    server = "svc"
    tool._tool_server_index = {f"{_server_tool_prefix(server)}_query": server}

    result2 = await tool._invoke_backend(f"{_server_tool_prefix(server)}_query", {"q": 2})
    assert result2.success and result2.message == "pool-ok"
    assert recorded[-1] == ("pool", server, "query", {"q": 2}, "u1")

    result3 = await tool._invoke_backend("unknown_tool", {})
    assert result3.success is False
    assert "不存在" in result3.message or "does not exist" in result3.message


def test_repeated_query_amount_hint_triggers_and_resets():
    """查询类工具连续相同参数 pending 第 3 次追加退避提示，非 pending 重置"""
    tool = MCPTool()
    tool_name = "mcp_svc_query_status"
    args = {"status": 0}
    first = ToolResult(success=True, data="任务处理中")
    second = ToolResult(success=True, data="任务处理中")
    third = ToolResult(success=True, data="任务处理中")

    tool._detect_and_hint_repeated_query(tool_name, args, first)
    tool._detect_and_hint_repeated_query(tool_name, args, second)
    assert first.data == second.data
    tool._detect_and_hint_repeated_query(tool_name, args, third)
    assert third.data != second.data
    assert tool._query_call_count == 3

    done = ToolResult(success=True, data="已完成")
    tool._detect_and_hint_repeated_query(tool_name, args, done)
    assert tool._query_call_count == 0
    assert tool._last_query_key is None


def test_non_query_failed_retry_injects_hint_on_third_failure():
    """非查询类工具连续失败第 3 次注入 task_wait 异步回退引导，成功重置计数"""
    tool = MCPTool()
    for _ in range(3):
        result = ToolResult(success=False, message="timeout")
        tool._maybe_hint_failed_retry("export_task", {"id": 1}, result)
    assert tool._non_query_fail_count == 3
    assert "task_wait" in result.message

    ok = ToolResult(success=True, message="done")
    tool._maybe_hint_failed_retry("export_task", {"id": 1}, ok)
    assert tool._non_query_fail_count == 0
    assert tool._last_fail_key is None


@pytest.mark.asyncio
async def test_connection_registry_helpers_and_shutdown():
    """注册表辅助：幂等熔断器/信号量缓存、后台启动判定、健康快照与空关闭"""
    registry = MCPConnectionRegistry()

    assert registry.has_background_startup() is False
    assert registry.health_snapshot([]) == []
    assert registry._breaker("svc") is registry._breaker("svc")
    assert registry._semaphore("svc") is registry._semaphore("svc")
    assert registry._entry_key("svc", None) == ("svc", "shared")
    assert registry._entry_key("svc", "u1") == ("svc", "shared")

    await registry.shutdown()
    assert registry._entries == {}
    assert registry.health_snapshot() == []


def test_connection_owner_token_fingerprint_stable():
    """令牌指纹不落明文、空值返回空串、同令牌稳定"""
    assert _token_fingerprint(None) == ""
    assert _token_fingerprint("") == ""
    fp1 = _token_fingerprint("secret-token")
    fp2 = _token_fingerprint("secret-token")
    assert fp1 == fp2 and len(fp1) == 16
    assert "secret" not in fp1
    assert _token_fingerprint("other-token") != fp1


def test_mcp_helpers_auth_expiry_and_truncation():
    """结构化 AUTH_EXPIRED 错误码与文本特征判定，超长响应保头尾截断"""
    from app.domain.agents.tools.mcp import (
        _is_auth_expired_response,
        _truncate_tool_response,
    )

    assert _is_auth_expired_response("[MCP_ERR:AUTH_EXPIRED] token invalid") is True
    assert _is_auth_expired_response("登录已过期,请重新登录") is True
    assert _is_auth_expired_response("查询成功,共3条记录") is False

    long_text = "a" * 40000
    truncated = _truncate_tool_response(long_text)
    assert len(truncated) < len(long_text)
    assert len(truncated) <= 30050
    assert "截断" in truncated or "unavailable" in truncated or "truncated" in truncated


@pytest.mark.asyncio
async def test_mcp_tool_invoke_timeout_without_callback_degrades_to_original_result():
    """同步超时标记在无 callback_manager 时降级返回原超时结果（不转异步）"""
    tool = MCPTool()
    timeout_result = ToolResult(
        success=True,
        data={"_timeout": True, "_tool_name": "slow_tool", "_arguments": {"x": 1}},
        message="timeout",
    )

    async def _manager_invoke(tool_name, arguments):
        return timeout_result

    tool._manager = type("M", (), {"invoke": staticmethod(_manager_invoke)})()
    assert tool._callback_manager is None

    result = await tool.invoke("mcp_svc_slow_tool", x=1)

    assert result is timeout_result
    assert result.data["_timeout"] is True
    assert tool._background_tasks == {}


@pytest.mark.asyncio
async def test_circuit_breaker_opens_then_recovers():
    """熔断器连续失败达阈值即打开快速失败，恢复窗口后半开放行，成功即闭合"""
    from app.domain.agents.tools.mcp_runtime.resilience import CircuitBreaker, CircuitState

    now = {"value": 100.0}
    breaker = CircuitBreaker(
        failure_threshold=2,
        recovery_seconds=30.0,
        clock=lambda: now["value"],
    )

    assert breaker.allow_request() is True
    breaker.record_failure()
    assert breaker.state == CircuitState.CLOSED
    breaker.record_failure()
    assert breaker.state == CircuitState.OPEN
    assert breaker.allow_request() is False

    now["value"] += 31.0
    assert breaker.state == CircuitState.HALF_OPEN
    assert breaker.allow_request() is True
    breaker.record_success()
    assert breaker.state == CircuitState.CLOSED
