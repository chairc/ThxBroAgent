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

"""A2A出站鉴权 - 访问远程Agent的请求头构建与可委派性判定

鉴权是出站委派的硬前置: 未配置有效凭证的服务一律禁止调用/委派,
由调用方给出可操作错误,不再默认放行匿名出站请求。

策略语义见 A2AAuthScheme:
- none: 未配置,禁止出站
- static_headers: auth_config.headers原样携带(网关级统一密钥)
- bearer_token: Authorization: Bearer <auth_config.token>
- api_key: auth_config.api_key写入auth_token_header(默认X-API-Key)
"""
from typing import Any, Dict, Optional

from app.domain.app_config.models.app_config import A2AAuthScheme, A2AServerConfig

# api_key策略默认注入头(与业务系统开放平台约定一致,可经auth_token_header覆盖)
DEFAULT_A2A_API_KEY_HEADER = "X-API-Key"


def _static_headers(server_config: A2AServerConfig) -> Dict[str, Any]:
    """提取static_headers策略的静态请求头(仅接受非空字典)"""
    headers = (server_config.auth_config or {}).get("headers")
    if isinstance(headers, dict):
        return {str(k): str(v) for k, v in headers.items() if k and v}
    return {}


def build_a2a_auth_headers(server_config: A2AServerConfig) -> Dict[str, Any]:
    """按服务鉴权策略构建出站请求头

    Returns:
        请求头字典。凭证缺失时返回空字典(由委派前置校验拦截,不发起请求)
    """
    scheme = server_config.auth_scheme
    auth_config = server_config.auth_config or {}

    if scheme == A2AAuthScheme.STATIC_HEADERS:
        return _static_headers(server_config)
    if scheme == A2AAuthScheme.BEARER_TOKEN:
        token = str(auth_config.get("token") or "").strip()
        return {"Authorization": f"Bearer {token}"} if token else {}
    if scheme == A2AAuthScheme.API_KEY:
        api_key = str(auth_config.get("api_key") or "").strip()
        if not api_key:
            return {}
        header_name = (server_config.auth_token_header or "").strip() or DEFAULT_A2A_API_KEY_HEADER
        return {header_name: api_key}
    return {}


def a2a_auth_block_reason(server_config: A2AServerConfig) -> Optional[str]:
    """判定服务是否可出站调用

    Returns:
        None表示鉴权已配置可委派;否则返回可操作的中文阻断原因
    """
    if server_config.auth_scheme == A2AAuthScheme.NONE:
        return (
            "该A2A服务未配置出站鉴权(安全策略禁止匿名委派),"
            "请管理员在A2A服务配置中选择鉴权方式并填写凭证"
        )
    if not build_a2a_auth_headers(server_config):
        return (
            f"该A2A服务[{server_config.auth_scheme.value}]鉴权凭证缺失或为空,"
            "请管理员补全凭证后重试"
        )
    return None
