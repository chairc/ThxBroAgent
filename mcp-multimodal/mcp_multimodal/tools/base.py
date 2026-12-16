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

"""工具注册公共契约：依赖容器与 URL 前置校验。"""
from dataclasses import dataclass
from typing import Callable, Optional

from mcp.server.fastmcp import FastMCP

from ..core.tool_response import error_response
from ..infrastructure.bigmodel_client import BigModelClient
from ..infrastructure.file_source import URL_ONLY_ERROR, is_url
from ..infrastructure.screenshot import ScreenshotCapture


@dataclass(frozen=True)
class ToolDependencies:
    """工具注册与执行所需的共享依赖。"""

    client: BigModelClient
    screenshot: ScreenshotCapture


ToolRegistrar = Callable[[FastMCP, ToolDependencies], Callable[..., object]]


def url_error(source: str) -> Optional[str]:
    """校验文件来源是否为 http(s) URL。

    Args:
        source: 工具入参中的文件来源

    Returns:
        非 URL 时返回统一错误响应；合法 URL 返回 None
    """
    if is_url(source):
        return None
    return error_response(URL_ONLY_ERROR)
