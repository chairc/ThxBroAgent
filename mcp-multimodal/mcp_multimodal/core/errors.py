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

"""服务内统一异常类型与 HTTP 错误映射。"""
from typing import Optional

import httpx


class BigModelAPIError(Exception):
    """BigModel API 调用异常。"""

    def __init__(self, message: str, status_code: Optional[int] = None) -> None:
        self.status_code = status_code
        super().__init__(message)


class FileLoadError(Exception):
    """文件加载异常。"""


def build_api_status_error(e: httpx.HTTPStatusError) -> BigModelAPIError:
    """把 HTTP 状态错误转换为带定位指引的 API 异常。

    Args:
        e: httpx 抛出的 HTTP 状态异常

    Returns:
        带状态码与排查提示的 BigModelAPIError
    """
    body = e.response.text[:500] if e.response.text else "(empty)"
    message = f"API调用失败 HTTP {e.response.status_code}: {body}"
    if e.response.status_code == 401:
        message += (
            "。BigModel鉴权失败: 请求头X-MCP-Api-Key携带了无效Key并覆盖了服务端配置,"
            "请检查接入方headers配置或服务端MULTIMODAL_API_KEY"
        )
    return BigModelAPIError(message, status_code=e.response.status_code)
