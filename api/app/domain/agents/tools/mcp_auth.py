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

"""MCP服务鉴权策略 - 请求头构建的单一实现(B模式)

多业务系统接入的策略化凭证管理: 按服务配置的auth_scheme决定凭证来源与注入方式,
预检(_check_server_reachable)/连接(sse/streamable_http)/自愈重连共用本实现,
消除多入口各写一套注入逻辑导致的漂移。

策略语义见 MCPServerAuthScheme 与 MCPServerConfig.resolved_auth_scheme:
- none/static_headers: 仅透传静态headers
- user_api_key: 注入管理员为本平台用户配置的个人API Key(B模式业务系统分发)
- service_account: 注入服务级OAuth2 client_credentials令牌
"""
import logging
from typing import Any, Dict, Optional

from app.domain.app_config.models.app_config import MCPServerAuthScheme, MCPServerConfig

logger = logging.getLogger(__name__)

# user_api_key策略默认注入头(与业务系统MCP密钥校验约定一致,可经auth_token_header覆盖)
DEFAULT_API_KEY_HEADER = "X-MCP-Api-Key"


def build_auth_headers(
    server_name: str,
    server_config: MCPServerConfig,
    user_api_key: Optional[str] = None,
    service_token: Optional[str] = None,
) -> Dict[str, Any]:
    """按服务鉴权策略构建请求头(静态headers + 策略化凭证注入)

    Args:
        server_name: MCP服务名(仅用于日志定位)
        server_config: MCP服务配置
        user_api_key: 用户级API Key(user_api_key策略消费,管理员分配MCP时统一配置)
        service_token: 服务级OAuth2客户端凭证令牌(service_account策略消费)

    Returns:
        合并后的请求头字典。凭证缺失时降级返回静态headers并告警
        (与MCP调用链"无凭证不阻断"语义一致,由业务系统401触发自愈/任务暂停)
    """
    headers: Dict[str, Any] = dict(server_config.headers or {})
    scheme = server_config.resolved_auth_scheme

    if scheme == MCPServerAuthScheme.USER_API_KEY:
        if user_api_key:
            header_name = (server_config.auth_token_header or "").strip() or DEFAULT_API_KEY_HEADER
            headers[header_name] = user_api_key
        else:
            logger.warning(
                f"MCP server [{server_name}] uses the user_api_key scheme but no user key is configured; "
                f"calls may fail (an administrator must configure the key when assigning MCP to users on this platform)"
            )
    elif scheme == MCPServerAuthScheme.SERVICE_ACCOUNT:
        if service_token:
            header_name = (server_config.auth_token_header or "").strip() or "Authorization"
            headers[header_name] = f"Bearer {service_token}"
        else:
            logger.warning(
                f"MCP server [{server_name}] uses the service_account scheme but no service token was provided "
                f"(check service_auth config and token service availability)"
            )
    # none/static_headers: 仅透传静态headers,无凭证注入

    return headers


def needs_auth_headers(server_config: MCPServerConfig) -> bool:
    """判断 MCP 服务是否需要携带鉴权头

    Args:
        server_config: MCP 服务配置

    Returns:
        bool: 需要鉴权头返回 True
    """
    return server_config.resolved_auth_scheme != MCPServerAuthScheme.NONE
