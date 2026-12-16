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

"""共享 HTTP 客户端：连接池复用、超时与网络异常退避重试。"""
import asyncio
import logging
from typing import Any, Dict, Optional

import httpx

from ..core.errors import BigModelAPIError, build_api_status_error

logger = logging.getLogger(__name__)

MAX_RETRIES = 2
RETRY_DELAY_SECONDS = 1.0
# api 主项目 MCP 客户端 call_tool 硬超时为 120s，工具调用必须在窗口内返回结果，
# 因此单次 HTTP 请求超时需小于该预算（视频理解耗时较长，单独放宽至 110s）
DEFAULT_TIMEOUT_SECONDS = 110.0


class HttpClient:
    """BigModel 请求共用的 httpx 客户端。

    连接池在服务生命周期内复用，由 ``aclose`` 统一关闭。
    """

    def __init__(self, timeout: float = DEFAULT_TIMEOUT_SECONDS) -> None:
        self._timeout = timeout
        self._http: Optional[httpx.AsyncClient] = None

    def _get_http(self) -> httpx.AsyncClient:
        """懒创建共享 HTTP 客户端，复用连接池。"""
        if self._http is None or self._http.is_closed:
            self._http = httpx.AsyncClient(timeout=self._timeout)
        return self._http

    async def aclose(self) -> None:
        """关闭共享 HTTP 客户端，由服务关闭阶段调用。"""
        if self._http is not None and not self._http.is_closed:
            await self._http.aclose()
        self._http = None

    async def _post(
        self,
        url: str,
        headers: Dict[str, str],
        *,
        timeout: Optional[float] = None,
        json: Optional[Dict[str, Any]] = None,
        data: Optional[Dict[str, str]] = None,
        files: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """执行 POST 并返回 JSON，网络异常退避重试，HTTP 状态错误快速失败。"""
        last_error: Optional[httpx.RequestError] = None
        for attempt in range(MAX_RETRIES + 1):
            try:
                resp = await self._get_http().post(
                    url,
                    headers=headers,
                    timeout=timeout if timeout is not None else self._timeout,
                    json=json,
                    data=data,
                    files=files,
                )
                resp.raise_for_status()
                return resp.json()
            except httpx.HTTPStatusError as e:
                raise build_api_status_error(e) from e
            except httpx.RequestError as e:
                last_error = e
                if attempt < MAX_RETRIES:
                    logger.warning(f"API request error (retry {attempt + 1}): {type(e).__name__}: {e}")
                    await asyncio.sleep(RETRY_DELAY_SECONDS * (attempt + 1))
        raise BigModelAPIError(
            f"API请求异常(已重试{MAX_RETRIES}次): {type(last_error).__name__}: {last_error}"
        ) from last_error

    async def post_json(
        self,
        url: str,
        headers: Dict[str, str],
        payload: Dict[str, Any],
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
    ) -> Dict[str, Any]:
        """JSON POST。"""
        return await self._post(url, headers, timeout=timeout, json=payload)

    async def post_bytes(
        self,
        url: str,
        headers: Dict[str, str],
        content: bytes,
        filename: str,
        form_fields: Dict[str, str],
    ) -> Dict[str, Any]:
        """Multipart POST（用于 OCR 等文件上传场景）。"""
        return await self._post(
            url,
            headers,
            data=form_fields,
            files={"file": (filename, content, "application/octet-stream")},
        )
