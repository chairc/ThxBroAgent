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

"""应用工厂：装配 FastMCP、生命周期、健康检查与请求级鉴权中间件。

文件来源契约: 仅支持 http(s) URL(如附件的OSS地址),不提供上传端点
"""
import logging
import os
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Optional

from mcp.server.fastmcp import FastMCP
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from .config import AppConfig
from .core.request_context import ApiKeyASGIMiddleware
from .infrastructure.bigmodel_client import BigModelClient
from .infrastructure.screenshot import ScreenshotCapture
from .tools import register_all_tools
from .tools.base import ToolDependencies

logger = logging.getLogger(__name__)


@dataclass
class ServiceState:
    """服务级共享组件，随应用生命周期创建与销毁。"""

    client: BigModelClient
    screenshot: ScreenshotCapture

    @property
    def tools(self) -> ToolDependencies:
        return ToolDependencies(client=self.client, screenshot=self.screenshot)


def create_mcp_server(config: AppConfig, state: ServiceState) -> FastMCP:
    """创建 FastMCP 实例并注册全部工具。

    Args:
        config: 应用配置
        state: 服务级共享组件

    Returns:
        已完成工具注册的 FastMCP 实例
    """
    # api_key 不再强制要求启动时配置: 可通过 X-MCP-Api-Key 请求头
    # 或 URL ?api_key=XXX 在请求时动态注入(见 core/request_context.py)
    if not config.multimodal.api_key:
        logger.warning(
            "MULTIMODAL_API_KEY is not configured; tool calls must pass it via the X-MCP-Api-Key request header"
        )

    mcp = FastMCP(
        name="mcp-multimodal",
        host=config.server.host,
        port=config.server.port,
        streamable_http_path="/mcp",
        stateless_http=True,
    )

    registered = register_all_tools(mcp, state.tools)
    logger.info(f"Multimodal MCP service initialized, {registered} tools registered")
    return mcp


def build_health_endpoint(state: ServiceState):
    """健康检查端点工厂。"""

    async def health_endpoint(request: Request) -> JSONResponse:
        return JSONResponse({
            "status": "ok",
            "screenshot": state.screenshot.available,
        })

    return health_endpoint


def create_app(config: Optional[AppConfig] = None):
    """创建 MCP 应用，将自定义路由注入 MCP streamable_http_app。

    Args:
        config: 应用配置；为空时从 MCP_CONFIG_PATH（默认 config.yaml）加载

    Returns:
        可交给 uvicorn 的 ASGI 应用
    """
    if config is None:
        config_path = os.environ.get("MCP_CONFIG_PATH", "config.yaml")
        config = AppConfig.load(config_path)

    state = ServiceState(
        client=BigModelClient(config.multimodal),
        screenshot=ScreenshotCapture(config.screenshot),
    )
    mcp = create_mcp_server(config, state)
    app = mcp.streamable_http_app()

    app.routes.insert(0, Route("/health", build_health_endpoint(state), methods=["GET"]))

    original_lifespan = getattr(app.router, "lifespan_context", None)

    @asynccontextmanager
    async def combined_lifespan(app: Starlette):
        try:
            await state.screenshot.start()
        except Exception as e:
            logger.warning(f"Failed to start Playwright screenshot service (webpage visual analysis tool unavailable): {e}")

        if original_lifespan:
            async with original_lifespan(app):
                yield
        else:
            yield

        await state.screenshot.stop()
        await state.client.aclose()

    app.router.lifespan_context = combined_lifespan
    # 注入 API Key 中间件: 从请求头/URL query 提取并写入 ContextVar
    # 必须在 lifespan 设置之后包装, 避免 lifespan 被中间件吞掉
    return ApiKeyASGIMiddleware(app)
