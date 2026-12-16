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

"""第三方 OAuth2 适配器公共辅助。

统一超时、响应大小限制、不安全重定向拒绝与错误归一化；不包含任何平台端点。
"""
import asyncio
import json
import logging
from typing import Any, Mapping, Optional

import httpx

logger = logging.getLogger(__name__)

# 单次外部请求超时（连接/读/写/池）
REQUEST_TIMEOUT_SECONDS = 10.0
# 外部响应体上限，防止异常/恶意大响应占用内存
MAX_RESPONSE_BYTES = 1024 * 1024


class OAuthHttpError(ValueError):
    """第三方请求失败（响应已归一化，不携带平台敏感原文）"""


async def _read_limited(response: httpx.Response) -> bytes:
    """按上限读取响应体

    Args:
        response: 已发起且未读取的流式响应

    Returns:
        响应体字节

    Raises:
        OAuthHttpError: 响应体超过上限
    """
    chunks = bytearray()
    async for chunk in response.aiter_bytes():
        chunks.extend(chunk)
        if len(chunks) > MAX_RESPONSE_BYTES:
            raise OAuthHttpError("third-party response too large")
    return bytes(chunks)


async def request_json(
        method: str,
        url: str,
        *,
        params: Optional[Mapping[str, Any]] = None,
        data: Optional[Mapping[str, Any]] = None,
        headers: Optional[Mapping[str, str]] = None,
        client: Optional[httpx.AsyncClient] = None,
        expect_object: bool = True,
) -> Any:
    """发起外部请求并解析 JSON（禁止跟随重定向）

    Args:
        method: HTTP 方法
        url: 固定 HTTPS 地址
        params: 查询参数
        data: 表单参数
        headers: 请求头
        client: 可注入的 httpx 客户端（测试用）
        expect_object: 是否要求响应为 JSON 对象

    Returns:
        解析后的 JSON 值

    Raises:
        OAuthHttpError: 网络失败、非 2xx、超限或响应格式不符合预期
    """
    owns_client = client is None
    http_client = client or httpx.AsyncClient(
        timeout=REQUEST_TIMEOUT_SECONDS, follow_redirects=False,
    )
    try:
        async with http_client.stream(
                method, url, params=params, data=data, headers=headers,
        ) as response:
            if response.is_redirect:
                raise OAuthHttpError("third-party redirect is not allowed")
            body = await _read_limited(response)
            status = response.status_code
    except httpx.HTTPError as e:
        # 只记录异常类型，不回显平台响应原文
        logger.warning("third-party request failed: %s (%s)", type(e).__name__, url.split("?")[0])
        raise OAuthHttpError("third-party request failed") from e
    finally:
        if owns_client:
            await http_client.aclose()

    if status < 200 or status >= 300:
        logger.warning("third-party request rejected: status=%s url=%s", status, url.split("?")[0])
        raise OAuthHttpError("third-party request rejected")

    try:
        payload = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as e:
        raise OAuthHttpError("third-party response is not valid JSON") from e
    if not isinstance(payload, dict) and expect_object:
        raise OAuthHttpError("third-party response is not a JSON object")
    return payload


async def probe_url(
        url: str,
        *,
        headers: Optional[Mapping[str, str]] = None,
        client: Optional[httpx.AsyncClient] = None,
) -> int:
    """探测固定端点可达性并返回耗时

    Args:
        url: 固定 HTTPS 地址
        headers: 请求头
        client: 可注入的 httpx 客户端（测试用）

    Returns:
        请求耗时（毫秒）

    Raises:
        OAuthHttpError: 网络失败或 5xx
    """
    owns_client = client is None
    http_client = client or httpx.AsyncClient(
        timeout=REQUEST_TIMEOUT_SECONDS, follow_redirects=False,
    )
    loop = asyncio.get_running_loop()
    try:
        started = loop.time()
        async with http_client.stream("GET", url, headers=headers) as response:
            # 授权端点对未登录请求常返回 3xx：能拿到响应即视为可达，
            # 但不跟随跳转，避免被第三方引导到任意主机
            await _read_limited(response)
            if response.status_code >= 500:
                raise OAuthHttpError("third-party endpoint unavailable")
        return int((loop.time() - started) * 1000)
    except httpx.HTTPError as e:
        raise OAuthHttpError("third-party endpoint unavailable") from e
    finally:
        if owns_client:
            await http_client.aclose()
