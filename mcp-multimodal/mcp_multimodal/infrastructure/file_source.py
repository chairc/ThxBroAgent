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

"""文件来源适配：仅接受 http(s) URL 的流式下载与页码解析。"""
import logging
import os
from typing import Tuple

import httpx

from ..core.errors import FileLoadError

logger = logging.getLogger(__name__)

# 下载大小上限: 防止恶意/超大 URL 文件耗尽内存
_MAX_DOWNLOAD_BYTES = 100 * 1024 * 1024

# 仅支持 URL 的统一错误提示（各工具共用）
URL_ONLY_ERROR = "仅支持URL方式传入，请提供文件的URL地址（如附件的OSS地址）"


def is_url(source: str) -> bool:
    """判断来源是否为 http(s) URL。"""
    return source.startswith("http://") or source.startswith("https://")


def parse_page_range(page_range: str, total: int, max_pages: int) -> Tuple[int, int]:
    """解析页码范围为 0-based 窗口 [start, end)。

    支持格式: ""（默认前 max_pages 页）/ "3"（单页）/ "2-6"（闭区间）/ "3-"（从第 3 页起）。
    页码从 1 开始，越界自动收敛；起止颠倒自动交换；无有效页时抛 ValueError。

    Args:
        page_range: 用户传入的页码表达式
        total: 文档总页数
        max_pages: 单次调用最大页数

    Returns:
        (start, end) 0-based 半开区间

    Raises:
        ValueError: 页码格式错误或起始页越界
    """
    text = (page_range or "").strip()
    if not text:
        return 0, min(total, max_pages)

    try:
        parts = text.split("-", 1)
        start = int(parts[0]) if parts[0].strip() else 1
        if len(parts) > 1:
            # "2-6" 闭区间 / "3-" 开区间到文档末页
            end = int(parts[1]) if parts[1].strip() else total
        else:
            # "3" 单页语法
            end = start
    except ValueError as e:
        raise ValueError(f"page_range格式错误: {text!r}, 应为如 '1-10'/'3'/'3-' 的页码区间") from e

    if start < 1 or end < 1:
        raise ValueError(f"page_range页码必须从1开始: {text!r}")
    if start > end:
        start, end = end, start

    end = min(end, total)
    if start > total:
        raise ValueError(f"page_range起始页{start}超出文档总页数{total}")
    # 单次调用页数上限保护（时间预算约束）
    end = min(end, start - 1 + max_pages)
    return start - 1, end


async def download_bytes(url: str) -> Tuple[bytes, str]:
    """从 URL 流式下载文件内容，受大小上限保护。

    Args:
        url: 文件 URL

    Returns:
        (文件字节, 文件名)

    Raises:
        FileLoadError: 下载失败或超过大小上限
    """
    try:
        async with httpx.AsyncClient(timeout=60.0, follow_redirects=True) as client:
            async with client.stream("GET", url) as resp:
                resp.raise_for_status()
                content_length = resp.headers.get("content-length")
                if content_length and int(content_length) > _MAX_DOWNLOAD_BYTES:
                    raise FileLoadError(
                        f"文件大小超过下载上限{_MAX_DOWNLOAD_BYTES // 1024 // 1024}MB: {url}"
                    )
                chunks = []
                received = 0
                async for chunk in resp.aiter_bytes():
                    received += len(chunk)
                    if received > _MAX_DOWNLOAD_BYTES:
                        raise FileLoadError(
                            f"文件大小超过下载上限{_MAX_DOWNLOAD_BYTES // 1024 // 1024}MB: {url}"
                        )
                    chunks.append(chunk)
                content = b"".join(chunks)

                cd = resp.headers.get("content-disposition", "")
                filename = ""
                if "filename=" in cd:
                    filename = cd.split("filename=")[-1].strip('" ')
                if not filename:
                    filename = os.path.basename(url.split("?")[0]) or "download"
            return content, filename
    except httpx.HTTPStatusError as e:
        raise FileLoadError(f"下载失败 HTTP {e.response.status_code}: {url}") from e
    except httpx.RequestError as e:
        raise FileLoadError(f"下载请求异常: {url}, {type(e).__name__}: {e}") from e


async def load_url_bytes(source: str) -> Tuple[bytes, str]:
    """统一文件加载入口：仅接受 http(s) URL 并下载。

    Args:
        source: 文件 URL

    Returns:
        (文件字节, 文件名)

    Raises:
        FileLoadError: 非 URL 来源或下载失败
    """
    if not is_url(source):
        raise FileLoadError(URL_ONLY_ERROR)
    return await download_bytes(source)
