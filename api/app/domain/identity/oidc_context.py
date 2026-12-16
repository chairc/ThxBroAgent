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

"""OIDC 协议无关的纯函数：PKCE 生成与回调上下文解析。"""
import base64
import hashlib
import secrets
from typing import Optional, Tuple
from urllib.parse import urlparse

from app.core.config import Settings, get_settings


def generate_pkce_pair() -> Tuple[str, str]:
    """生成 PKCE S256 的 code_verifier 与 code_challenge

    Returns:
        (code_verifier, code_challenge)
    """
    code_verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
    code_challenge = base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")
    return code_verifier, code_challenge


def _extract_origin(url: str) -> str:
    """从 URL 提取 Origin(scheme://host[:port]),非法 URL 返回空串

    Args:
        url: 待解析 URL

    Returns:
        Origin 字符串;无法解析时返回空串
    """
    try:
        parsed = urlparse((url or "").strip())
        if parsed.scheme and parsed.netloc:
            return f"{parsed.scheme}://{parsed.netloc}".rstrip("/")
    except Exception:
        pass
    return ""


def resolve_callback_uri(
        callback_uri: Optional[str] = None,
        origin: Optional[str] = None,
        referer: Optional[str] = None,
        settings: Optional[Settings] = None,
) -> str:
    """按请求来源解析前端回调地址

    匹配优先级: 显式 callback_uri(须与白名单完全一致)
              > Origin 头 > Referer 头 > 白名单首项。

    Args:
        callback_uri: 前端显式上报的回调地址
        origin: 请求 Origin 头
        referer: 请求 Referer 头
        settings: 配置(默认取全局单例)

    Returns:
        匹配到的回调地址

    Raises:
        ValueError: 未配置任何回调地址
    """
    settings = settings or get_settings()
    whitelist = settings.oidc_redirect_uri_list
    if not whitelist:
        raise ValueError("回调地址未配置")

    default_callback = whitelist[0]
    request_origin = _extract_origin(origin or "") or _extract_origin(referer or "")

    if callback_uri and callback_uri in whitelist:
        return callback_uri
    if request_origin:
        for candidate in whitelist:
            if _extract_origin(candidate) == request_origin:
                return candidate
    return default_callback


def resolve_oidc_context(
        callback_uri: Optional[str] = None,
        origin: Optional[str] = None,
        referer: Optional[str] = None,
        settings: Optional[Settings] = None,
) -> Tuple[str, str]:
    """按请求来源解析回调地址与 OIDC issuer

    匹配优先级: 显式 callback_uri(须与白名单完全一致)
              > Origin 头 > Referer 头 > 白名单首项。
    请求来源命中公网 Origin 白名单时使用 oidc_public_issuer,否则使用 oidc_issuer。

    Args:
        callback_uri: 前端显式上报的回调地址
        origin: 请求 Origin 头
        referer: 请求 Referer 头
        settings: 配置(默认取全局单例)

    Returns:
        (matched_callback_uri, issuer)

    Raises:
        ValueError: OIDC 未配置(无可用回调地址或 issuer)
    """
    settings = settings or get_settings()
    if not settings.is_oidc_configured or not settings.oidc_redirect_uri_list:
        raise ValueError("单点登录未配置")

    callback = resolve_callback_uri(callback_uri, origin, referer, settings)
    request_origin = _extract_origin(origin or "") or _extract_origin(referer or "")
    if not request_origin and callback_uri:
        request_origin = _extract_origin(callback_uri)

    public_origins = settings.oidc_public_origin_list
    is_public = bool(request_origin) and request_origin.rstrip("/") in public_origins
    issuer = (
        settings.oidc_public_issuer.strip()
        if is_public and settings.oidc_public_issuer.strip()
        else settings.oidc_issuer.strip()
    )
    return callback, issuer
