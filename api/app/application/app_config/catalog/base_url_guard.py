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

"""模型 Base URL 安全校验。

默认拒绝私网/回环/链路本地/保留地址，防止用户借模型配置探测内网；
开关 `MODEL_ALLOW_PRIVATE_BASE_URL=true` 可用于自建内网推理服务。
"""
import asyncio
import ipaddress
import socket
from typing import List
from urllib.parse import urlparse

from app.core.i18n import localized


class UnsafeBaseURLError(ValueError):
    """Base URL 不安全（协议非法或指向受限地址）"""


def _is_blocked_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """判断 IP 是否落在受限网段

    Args:
        ip: IP 地址对象
    """
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_multicast
        or ip.is_unspecified
    )


async def _resolve_host(host: str) -> List[str]:
    """解析域名到 IP 列表

    Args:
        host: 主机名
    """
    loop = asyncio.get_running_loop()
    infos = await loop.run_in_executor(
        None,
        lambda: socket.getaddrinfo(host, None, type=socket.SOCK_STREAM),
    )
    return list({info[4][0] for info in infos})


def _check_host_literal(host: str) -> None:
    """主机名为 IP 字面量时直接校验

    Args:
        host: 主机名或 IP
    """
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return
    if _is_blocked_ip(ip):
        raise UnsafeBaseURLError(str(localized("Base URL must not point to a private or loopback address")))


async def validate_base_url(base_url: str, allow_private: bool = False) -> str:
    """校验并归一化 Base URL

    Args:
        base_url: 待校验地址
        allow_private: 是否允许私网/回环地址

    Returns:
        去除首尾空白后的地址

    Raises:
        UnsafeBaseURLError: 协议非法、缺少主机或指向受限地址
    """
    value = (base_url or "").strip()
    parsed = urlparse(value)
    if parsed.scheme not in ("http", "https"):
        raise UnsafeBaseURLError(str(localized("Base URL must start with http:// or https://")))
    host = parsed.hostname or ""
    if not host:
        raise UnsafeBaseURLError(str(localized("Base URL is missing a host")))
    if allow_private:
        return value

    _check_host_literal(host)
    try:
        resolved = await _resolve_host(host)
    except OSError as e:
        raise UnsafeBaseURLError(str(localized("Base URL hostname cannot be resolved"))) from e
    for address in resolved:
        try:
            ip = ipaddress.ip_address(address)
        except ValueError:
            continue
        if _is_blocked_ip(ip):
            raise UnsafeBaseURLError(str(localized("Base URL resolves to a private or loopback address")))
    return value
