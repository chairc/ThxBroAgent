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

"""请求级 API Key 上下文。

从 MCP 请求头或 URL query string 读取 api_key，通过 ContextVar 在请求生命周期内
传递，供 BigModelClient 动态鉴权使用。

优先级（高→低）:
    1. X-MCP-Api-Key 请求头（推荐，不暴露在 URL/日志中）
    2. URL query param ?api_key=XXX（向后兼容）
    3. 环境变量 MULTIMODAL_API_KEY / config.yaml（由 client 层回退处理）
"""
from contextvars import ContextVar
from typing import Optional
from urllib.parse import parse_qs

# 请求头名称（与 api 项目 MCP 管理界面 headers 字段配置一致）
_API_KEY_HEADER = "X-MCP-Api-Key"
# URL query 参数名（向后兼容）
_API_KEY_QUERY_PARAM = "api_key"

# 当前请求的 API Key，由 ApiKeyASGIMiddleware 在请求入口设置
_request_api_key: ContextVar[Optional[str]] = ContextVar("request_api_key", default=None)


def get_request_api_key() -> Optional[str]:
    """获取当前请求上下文中的 API Key，无则返回 None（由调用方回退到配置默认值）。"""
    return _request_api_key.get()


def set_request_api_key(api_key: Optional[str]) -> None:
    """设置当前请求上下文的 API Key。"""
    _request_api_key.set(api_key)


def _extract_api_key(scope: dict) -> Optional[str]:
    """从 ASGI scope 中提取 API Key。

    优先级: X-MCP-Api-Key 请求头 > URL query param ?api_key=XXX

    Args:
        scope: ASGI 请求 scope

    Returns:
        提取到的 API Key，未找到则返回 None
    """
    # 1. 优先从请求头提取（推荐方式）
    # ASGI 规范要求 header 名称小写，此处做大小写不敏感比较以增强容错
    target_header = _API_KEY_HEADER.lower().encode("latin-1")
    for name, value in scope.get("headers", []):
        if name.lower() == target_header:
            return value.decode("utf-8", errors="replace")

    # 2. 回退到 URL query param（向后兼容）
    query_string = scope.get("query_string", b"").decode("utf-8", errors="replace")
    if query_string:
        params = parse_qs(query_string)
        api_key_values = params.get(_API_KEY_QUERY_PARAM)
        if api_key_values:
            return api_key_values[0]

    return None


class ApiKeyASGIMiddleware:
    """ASGI 中间件：从请求头或 URL query 提取 api_key 并写入 ContextVar。

    采用纯 ASGI 实现而非 Starlette BaseHTTPMiddleware，避免额外的 task 派生，
    保证 ContextVar 在同一请求的整个调用链中可见。
    """

    def __init__(self, app):
        self._app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            api_key = _extract_api_key(scope)
            if api_key:
                set_request_api_key(api_key)
        try:
            await self._app(scope, receive, send)
        finally:
            # 请求结束后清理，避免在长连接/连接池场景下泄漏到后续请求
            set_request_api_key(None)
