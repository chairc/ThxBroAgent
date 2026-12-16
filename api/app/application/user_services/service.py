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

"""用户自建MCP/A2A服务配置服务

职责:
- 归属隔离: 仅允许操作 owner_user_id == 当前用户 的配置, 全局配置对普通用户不可见;
- 安全约束: 限制可配置鉴权类型/传输方式, A2A必须配置鉴权, 禁止SSRF回环目标;
- 凭证保护: 响应仅回显脱敏值, 更新时支持回传脱敏值保持原凭证;
- 配额: 单用户可自建数量与MCP超时/并发上限, 超限明确报错;
- 运行时: 写入后仅失效当前用户工具配置缓存, 不影响其他用户与管理员流程。
"""
import asyncio
import ipaddress
import logging
import re
import socket
from typing import Dict, Any, List, Optional, Union
from urllib.parse import urlparse

from app.application.errors.exceptions import BadRequestError, ForbiddenError, NotFoundError
from app.domain.app_config.models.app_config import (
    A2AAuthScheme,
    A2AServerConfig,
    MCPServerAuthScheme,
    MCPServerConfig,
    MCPTransport,
)
from app.domain.ports.storage.uow import IUnitOfWork
from app.domain.agents.tools.a2a_auth import a2a_auth_block_reason
from app.domain.ports.runtime.providers import invalidate_user_tool_config
from app.application.user_services.models import (
    CreateUserA2AServerRequest,
    CreateUserMCPServerRequest,
    UpdateUserA2AServerRequest,
    UpdateUserMCPServerRequest,
    UserA2AServerItem,
    UserMCPServerItem,
)
from app.core.config import get_settings
from app.core.i18n import localized

logger = logging.getLogger(__name__)

# 用户自建配置固定分类: 与system/platform隔离, 运行时按owner而非category放行
USER_SERVICE_CATEGORY = "user"
# 用户可配置的MCP鉴权策略: 禁止user_api_key(需管理员分发)与service_account(平台凭证)
_USER_MCP_AUTH_SCHEMES = {MCPServerAuthScheme.NONE, MCPServerAuthScheme.STATIC_HEADERS}
# 用户可配置的A2A鉴权策略: 全部为非none的出站凭证策略
_USER_A2A_AUTH_SCHEMES = {
    A2AAuthScheme.STATIC_HEADERS, A2AAuthScheme.BEARER_TOKEN, A2AAuthScheme.API_KEY,
}
# 用户可配置的MCP传输方式: 禁止stdio(等价于在API主机执行任意命令)
_USER_MCP_TRANSPORTS = {MCPTransport.STREAMABLE_HTTP, MCPTransport.SSE}

_SERVER_NAME_PATTERN = re.compile(r"[a-zA-Z0-9_-]+")
_SENSITIVE_HEADER_PATTERN = re.compile(
    r"(authorization|token|secret|password|passwd|api[-_]?key|cookie|credential)", re.I,
)
_MASK_PREFIX = "****"


def mask_secret(value: Any) -> str:
    """脱敏单个凭证值: 保留末4位便于用户辨认, 永不回传完整明文

    Args:
        value: 取值
    """
    text = "" if value is None else str(value)
    if not text:
        return ""
    if len(text) <= 8:
        return "******"
    return f"{_MASK_PREFIX}{text[-4:]}"


def mask_headers(headers: Optional[Dict[str, Any]]) -> Dict[str, str]:
    """脱敏请求头: 仅敏感头名脱敏, 非敏感头(如Content-Type)原样展示

    Args:
        headers: 请求头
    """
    masked: Dict[str, str] = {}
    for key, value in (headers or {}).items():
        text = "" if value is None else str(value)
        masked[str(key)] = mask_secret(text) if _SENSITIVE_HEADER_PATTERN.search(str(key)) else text
    return masked


def mask_auth_config(scheme: A2AAuthScheme, auth_config: Optional[Dict[str, Any]]) -> Dict[str, str]:
    """脱敏A2A凭证载体: headers逐项脱敏, 其余凭证字段整体脱敏

    Args:
        scheme: 认证方案
        auth_config: 认证配置
    """
    masked: Dict[str, str] = {}
    for key, value in (auth_config or {}).items():
        if key == "headers" and isinstance(value, dict):
            for header_name, header_value in value.items():
                masked[f"headers.{header_name}"] = mask_secret(header_value)
        else:
            masked[str(key)] = mask_secret(value)
    return masked


def merge_masked_headers(new_headers: Dict[str, Any], old_headers: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """合并脱敏请求头: 回传值以****开头时沿用原值, 避免编辑后凭证丢失

    Args:
        new_headers: 新的请求头
        old_headers: 旧的请求头
    """
    old = {str(k): v for k, v in (old_headers or {}).items()}
    merged: Dict[str, Any] = {}
    for key, value in (new_headers or {}).items():
        if isinstance(value, str) and value.startswith(_MASK_PREFIX) and str(key) in old:
            merged[str(key)] = old[str(key)]
        else:
            merged[str(key)] = value
    return merged


def merge_masked_auth_config(
        new_config: Dict[str, Any], old_config: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    """合并脱敏A2A凭证: 支持headers嵌套结构与直接凭证字段的脱敏回传

    Args:
        new_config: 新配置
        old_config: 旧配置
    """
    old = old_config or {}
    merged: Dict[str, Any] = {}
    for key, value in (new_config or {}).items():
        if key == "headers" and isinstance(value, dict):
            old_headers = old.get("headers") if isinstance(old.get("headers"), dict) else {}
            merged["headers"] = merge_masked_headers(value, old_headers)
        elif isinstance(value, str) and value.startswith(_MASK_PREFIX) and key in old:
            merged[key] = old[key]
        else:
            merged[key] = value
    return merged


def _parse_enum(enum_cls, value: str, field_label: str):
    """解析枚举值, 非法值返回明确400错误"""
    try:
        return enum_cls(value)
    except ValueError:
        allowed = "/".join(item.value for item in enum_cls)
        raise BadRequestError(localized("Unsupported {field_label} [{value}], allowed values: {allowed}", field_label=field_label, value=value, allowed=allowed))


# 出站SSRF拦截: 私网/保留/组播/云元数据地址段(用户自建MCP与A2A共用)
_BLOCKED_IPV4_NETWORKS = tuple(ipaddress.ip_network(item) for item in (
    "0.0.0.0/8",        # 本网络
    "10.0.0.0/8",       # 私网A
    "100.64.0.0/10",    # 运营商级NAT
    "127.0.0.0/8",      # 回环
    "169.254.0.0/16",   # 链路本地(含云元数据169.254.169.254)
    "172.16.0.0/12",    # 私网B
    "192.0.0.0/24",     # IETF协议保留
    "192.168.0.0/16",   # 私网C
    "198.18.0.0/15",    # 基准测试保留
    "224.0.0.0/4",      # 组播
    "240.0.0.0/4",      # 保留/广播
))
_BLOCKED_IPV6_NETWORKS = tuple(ipaddress.ip_network(item) for item in (
    "::/128",           # 未指定地址
    "::1/128",          # 回环
    "fc00::/7",         # 唯一本地地址(IPv6私网)
    "fe80::/10",        # 链路本地
    "ff00::/8",         # 组播
))
# 云厂商元数据地址(已含在169.254.0.0/16内, 单独列出便于审计)
_CLOUD_METADATA_IPS = frozenset({"169.254.169.254"})
# 域名解析总超时(秒): 避免恶意/故障DNS拖住配置保存请求
_DNS_RESOLVE_TIMEOUT_SECONDS = 2.0


def _is_blocked_ip(ip: Union[str, ipaddress.IPv4Address, ipaddress.IPv6Address]) -> bool:
    """判断IP是否属于私网/保留/组播/云元数据地址(SSRF高风险出站目标)

    入参支持IP字符串或ipaddress地址对象; 无法解析的字符串一律视为不安全。
    """
    if isinstance(ip, str):
        candidate = ip.split("%", 1)[0].strip()
        if candidate in _CLOUD_METADATA_IPS:
            return True
        try:
            address = ipaddress.ip_address(candidate)
        except ValueError:
            return True
    else:
        address = ip
    # IPv4-mapped IPv6(::ffff:10.0.0.1)按其真实IPv4地址判断
    if address.version == 6 and address.ipv4_mapped is not None:
        return _is_blocked_ip(address.ipv4_mapped)
    networks = _BLOCKED_IPV4_NETWORKS if address.version == 4 else _BLOCKED_IPV6_NETWORKS
    return any(address in network for network in networks)


def _parse_ip_literal(host: str) -> Optional[Union[ipaddress.IPv4Address, ipaddress.IPv6Address]]:
    """尝试把host按IP字面量解析, 非IP(普通域名)返回None"""
    try:
        return ipaddress.ip_address(host)
    except ValueError:
        return None


def _resolve_host_addresses(host: str, port: int) -> List[str]:
    """同步DNS解析(在线程池中执行): 返回全部解析结果, 供调用方逐个校验"""
    infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return [str(info[4][0]) for info in infos]


async def _validate_resolved_host(host: str, port: int) -> None:
    """DNS解析后校验: 任一解析结果命中私网/保留段即拒绝, 解析失败同样拒绝"""
    loop = asyncio.get_running_loop()
    try:
        addresses = await asyncio.wait_for(
            loop.run_in_executor(None, _resolve_host_addresses, host, port),
            timeout=_DNS_RESOLVE_TIMEOUT_SECONDS,
        )
    except asyncio.TimeoutError:
        raise BadRequestError("Domain resolution timed out and outbound safety cannot be verified, please try again later")
    except (OSError, UnicodeError):
        # socket.gaierror为OSError子类, 统一按解析失败处理
        raise BadRequestError(localized("The domain cannot be resolved, so outbound safety cannot be verified: {host}", host=host))
    if not addresses:
        raise BadRequestError(localized("The domain cannot be resolved, so outbound safety cannot be verified: {host}", host=host))
    for address in addresses:
        if _is_blocked_ip(address):
            raise BadRequestError(
                localized("The domain [{host}] resolves to an internal address [{address}] and cannot be configured as an outbound service", host=host, address=address)
            )


async def _validate_outbound_url(url: str) -> None:
    """出站URL校验: 仅http/https, 禁止私网/保留/云元数据地址(降低SSRF风险)

    残余风险: 本校验在保存/更新配置时执行, DNS解析与真实建连之间仍存在
    DNS rebinding 时间窗(解析结果可被替换为内网地址); 连接期必须按实际解析
    结果再次校验, 不能仅依赖本函数。
    """
    parsed = urlparse((url or "").strip())
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise BadRequestError("The service URL must be a valid http/https address")
    try:
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
    except ValueError:
        raise BadRequestError("The service URL must be a valid http/https address")
    host = parsed.hostname.lower()
    # 保留原有回环/链路本地拦截与文案, 避免破坏既有调用方与测试断言
    blocked = (
        host in {"localhost", "localhost.localdomain", "metadata.google.internal", "0.0.0.0"},
        host.startswith("127."),
        host.startswith("169.254."),
        host in {"::1", "[::1]"},
    )
    if any(blocked):
        raise BadRequestError("The service URL must not point to loopback or link-local addresses")
    literal_ip = _parse_ip_literal(host)
    if literal_ip is not None:
        if _is_blocked_ip(literal_ip):
            raise BadRequestError(localized("The service URL must not point to an internal or reserved address [{literal_ip}]", literal_ip=literal_ip))
        return
    # 域名场景: 解析全部A/AAAA记录后逐个校验(任一命中内网即拒绝)
    await _validate_resolved_host(host, port)


class UserServiceConfigService:
    """用户自建MCP/A2A服务配置服务(归属隔离 + 凭证脱敏 + 配额护栏)"""

    def __init__(self, uow_factory) -> None:
        self._uow_factory = uow_factory

    # ==================== MCP ====================

    async def list_mcp_servers(self, user_id: str) -> List[UserMCPServerItem]:
        """列出当前用户自建的MCP服务(全局配置对普通用户不可见)

        Args:
            user_id: 用户 ID
        """
        async with self._uow_factory() as uow:
            named_configs = await uow.mcp_server.get_by_owner(user_id)
        return [self._mcp_item(name, cfg) for name, cfg in named_configs]

    async def create_mcp_server(
            self, user_id: str, request: CreateUserMCPServerRequest,
    ) -> UserMCPServerItem:
        """新增用户自建MCP服务(配额/鉴权/传输/URL校验)

        Args:
            user_id: 用户 ID
            request: 请求对象
        """
        name = (request.server_name or "").strip()
        if not _SERVER_NAME_PATTERN.fullmatch(name):
            raise BadRequestError(
                "MCP service names may only contain English letters, digits, hyphens and underscores (e.g. qqmap, a-b_c123); put the Chinese name in the description field"
            )
        auth_scheme = self._user_mcp_auth_scheme(request.auth_scheme)
        config = MCPServerConfig(
            transport=self._user_mcp_transport(request.transport),
            enabled=request.enabled,
            description=request.description,
            url=(request.url or "").strip(),
            # 仅static_headers需要请求头凭证,其他策略不落库以免残留无用凭证
            headers=(
                dict(request.headers or {})
                if auth_scheme == MCPServerAuthScheme.STATIC_HEADERS else {}
            ),
            auth_scheme=auth_scheme,
            auth_token_header=request.auth_token_header,
            requires_auth=False,
            invoke_timeout=request.invoke_timeout,
            max_concurrency=request.max_concurrency,
            category=USER_SERVICE_CATEGORY,
            owner_user_id=user_id,
            cacheable_tools=[],
            idempotent_tools=[],
        )
        await self._validate_user_mcp_config(config)
        settings = get_settings()
        async with self._uow_factory() as uow:
            if await uow.mcp_server.get_by_name(name):
                raise BadRequestError(localized("MCP service name [{name}] is already taken, please choose another name", name=name))
            count = await uow.mcp_server.count_by_owner(user_id)
            if count >= settings.user_service_max_mcp_servers:
                raise BadRequestError(
                    localized("The number of self-hosted MCP services has reached the limit ({user_service_max_mcp_servers}), delete unused services first; contact a super administrator for a higher quota", user_service_max_mcp_servers=settings.user_service_max_mcp_servers)
                )
            await uow.mcp_server.save(config, name)
        await invalidate_user_tool_config(user_id)
        logger.info(
            "user-defined MCP service write: action=create user=%s resource=%s scheme=%s",
            user_id, name, config.auth_scheme.value,
        )
        return self._mcp_item(name, config)

    async def update_mcp_server(
            self, user_id: str, name: str, request: UpdateUserMCPServerRequest,
    ) -> UserMCPServerItem:
        """更新当前用户自建MCP服务(仅覆盖显式提交字段)

        Args:
            user_id: 用户 ID
            name: 名称
            request: 请求对象
        """
        async with self._uow_factory() as uow:
            existing = await self._owned_mcp(uow, user_id, name)
            config = existing.model_copy(deep=True)
            fields = request.model_fields_set

            if "transport" in fields and request.transport is not None:
                config.transport = self._user_mcp_transport(request.transport)
            if "enabled" in fields and request.enabled is not None:
                config.enabled = request.enabled
            if "description" in fields:
                config.description = request.description
            if "url" in fields and request.url is not None:
                config.url = request.url.strip()
            if "auth_scheme" in fields and request.auth_scheme is not None:
                config.auth_scheme = self._user_mcp_auth_scheme(request.auth_scheme)
            if "auth_token_header" in fields:
                config.auth_token_header = request.auth_token_header
            if "headers" in fields and request.headers is not None:
                config.headers = merge_masked_headers(request.headers, existing.headers)
            if "invoke_timeout" in fields and request.invoke_timeout is not None:
                config.invoke_timeout = request.invoke_timeout
            if "max_concurrency" in fields and request.max_concurrency is not None:
                config.max_concurrency = request.max_concurrency

            config.category = USER_SERVICE_CATEGORY
            config.owner_user_id = user_id
            config.cacheable_tools = []
            config.idempotent_tools = []
            # 切离static_headers时清除历史请求头,避免无用凭证明文残留
            if config.auth_scheme != MCPServerAuthScheme.STATIC_HEADERS:
                config.headers = {}
            await self._validate_user_mcp_config(config)
            await uow.mcp_server.save(config, name)
        await invalidate_user_tool_config(user_id)
        logger.info(
            "user-defined MCP service write: action=update user=%s resource=%s fields=%s",
            user_id, name, ",".join(sorted(fields)),
        )
        return self._mcp_item(name, config)

    async def set_mcp_server_enabled(
            self, user_id: str, name: str, enabled: bool,
    ) -> UserMCPServerItem:
        """启用/禁用当前用户自建MCP服务

        Args:
            user_id: 用户 ID
            name: 名称
            enabled: 是否启用
        """
        async with self._uow_factory() as uow:
            config = await self._owned_mcp(uow, user_id, name)
            config.enabled = enabled
            await uow.mcp_server.save(config, name)
        await invalidate_user_tool_config(user_id)
        logger.info(
            "user-defined MCP service write: action=set_enabled user=%s resource=%s enabled=%s",
            user_id, name, enabled,
        )
        return self._mcp_item(name, config)

    async def delete_mcp_server(self, user_id: str, name: str) -> None:
        """删除当前用户自建MCP服务

        Args:
            user_id: 用户 ID
            name: 名称
        """
        async with self._uow_factory() as uow:
            await self._owned_mcp(uow, user_id, name)
            await uow.mcp_server.delete_by_name(name)
        await invalidate_user_tool_config(user_id)
        logger.info("user-defined MCP service write: action=delete user=%s resource=%s", user_id, name)

    # ==================== A2A ====================

    async def list_a2a_servers(self, user_id: str) -> List[UserA2AServerItem]:
        """列出当前用户自建的A2A服务

        Args:
            user_id: 用户 ID
        """
        async with self._uow_factory() as uow:
            configs = await uow.a2a_server.get_by_owner(user_id)
        return [self._a2a_item(cfg) for cfg in configs]

    async def create_a2a_server(
            self, user_id: str, request: CreateUserA2AServerRequest,
    ) -> UserA2AServerItem:
        """新增用户自建A2A服务(鉴权为非none硬前置)

        Args:
            user_id: 用户 ID
            request: 请求对象
        """
        config = A2AServerConfig(
            base_url=(request.base_url or "").strip(),
            enabled=request.enabled,
            auth_scheme=self._user_a2a_auth_scheme(request.auth_scheme),
            auth_token_header=request.auth_token_header,
            auth_config=dict(request.auth_config or {}),
            category=USER_SERVICE_CATEGORY,
            owner_user_id=user_id,
        )
        await self._validate_user_a2a_config(config)
        settings = get_settings()
        async with self._uow_factory() as uow:
            count = await uow.a2a_server.count_by_owner(user_id)
            if count >= settings.user_service_max_a2a_servers:
                raise BadRequestError(
                    localized("The number of self-hosted A2A services has reached the limit ({user_service_max_a2a_servers}), delete unused services first; contact a super administrator for a higher quota", user_service_max_a2a_servers=settings.user_service_max_a2a_servers)
                )
            await uow.a2a_server.save(config)
        await invalidate_user_tool_config(user_id)
        logger.info(
            "user-defined A2A service write: action=create user=%s resource=%s scheme=%s",
            user_id, config.id, config.auth_scheme.value,
        )
        return self._a2a_item(config)

    async def update_a2a_server(
            self, user_id: str, server_id: str, request: UpdateUserA2AServerRequest,
    ) -> UserA2AServerItem:
        """更新当前用户自建A2A服务(不得将鉴权降级为none)

        Args:
            user_id: 用户 ID
            server_id: 服务端 ID
            request: 请求对象
        """
        async with self._uow_factory() as uow:
            existing = await self._owned_a2a(uow, user_id, server_id)
            config = existing.model_copy(deep=True)
            fields = request.model_fields_set

            if "base_url" in fields and request.base_url is not None:
                config.base_url = request.base_url.strip()
            if "enabled" in fields and request.enabled is not None:
                config.enabled = request.enabled
            if "auth_scheme" in fields and request.auth_scheme is not None:
                config.auth_scheme = self._user_a2a_auth_scheme(request.auth_scheme)
            if "auth_token_header" in fields:
                config.auth_token_header = request.auth_token_header
            if "auth_config" in fields and request.auth_config is not None:
                config.auth_config = merge_masked_auth_config(
                    request.auth_config, existing.auth_config,
                )

            config.category = USER_SERVICE_CATEGORY
            config.owner_user_id = user_id
            await self._validate_user_a2a_config(config)
            await uow.a2a_server.save(config)
        await invalidate_user_tool_config(user_id)
        logger.info(
            "user-defined A2A service write: action=update user=%s resource=%s fields=%s",
            user_id, server_id, ",".join(sorted(fields)),
        )
        return self._a2a_item(config)

    async def set_a2a_server_enabled(
            self, user_id: str, server_id: str, enabled: bool,
    ) -> UserA2AServerItem:
        """启用/禁用当前用户自建A2A服务

        Args:
            user_id: 用户 ID
            server_id: 服务端 ID
            enabled: 是否启用
        """
        async with self._uow_factory() as uow:
            config = await self._owned_a2a(uow, user_id, server_id)
            config.enabled = enabled
            await uow.a2a_server.save(config)
        await invalidate_user_tool_config(user_id)
        logger.info(
            "user-defined A2A service write: action=set_enabled user=%s resource=%s enabled=%s",
            user_id, server_id, enabled,
        )
        return self._a2a_item(config)

    async def delete_a2a_server(self, user_id: str, server_id: str) -> None:
        """删除当前用户自建A2A服务

        Args:
            user_id: 用户 ID
            server_id: 服务端 ID
        """
        async with self._uow_factory() as uow:
            await self._owned_a2a(uow, user_id, server_id)
            await uow.a2a_server.delete_by_id(server_id)
        await invalidate_user_tool_config(user_id)
        logger.info("user-defined A2A service write: action=delete user=%s resource=%s", user_id, server_id)

    # ==================== 归属与校验 ====================

    @staticmethod
    async def _owned_mcp(uow: IUnitOfWork, user_id: str, name: str) -> MCPServerConfig:
        """加载并校验MCP归属: 不存在404, 非本人(含全局配置)403"""
        config = await uow.mcp_server.get_by_name(name)
        if not config:
            raise NotFoundError(localized("MCP service [{name}] not found", name=name))
        if config.owner_user_id != user_id:
            raise ForbiddenError(
                localized("You cannot access MCP service [{name}]: only the service owner can configure it; to enable or disable it on their behalf or transfer ownership, contact a super administrator", name=name)
            )
        return config

    @staticmethod
    async def _owned_a2a(uow: IUnitOfWork, user_id: str, server_id: str) -> A2AServerConfig:
        """加载并校验A2A归属: 不存在404, 非本人(含全局配置)403"""
        config = await uow.a2a_server.get_by_id(server_id)
        if not config:
            raise NotFoundError(localized("A2A service [{server_id}] not found", server_id=server_id))
        if config.owner_user_id != user_id:
            raise ForbiddenError(
                localized("You cannot access A2A service [{server_id}]: only the service owner can configure it; to enable or disable it on their behalf or transfer ownership, contact a super administrator", server_id=server_id)
            )
        return config

    @staticmethod
    def _user_mcp_transport(value: str) -> MCPTransport:
        transport = _parse_enum(MCPTransport, value or MCPTransport.STREAMABLE_HTTP.value, "MCP传输方式")
        if transport not in _USER_MCP_TRANSPORTS:
            raise BadRequestError("User-created MCP services only support streamable_http/sse transport, stdio (command execution) is not allowed")
        return transport

    @staticmethod
    def _user_mcp_auth_scheme(value: str) -> MCPServerAuthScheme:
        scheme = _parse_enum(MCPServerAuthScheme, value or MCPServerAuthScheme.NONE.value, "MCP鉴权策略")
        if scheme not in _USER_MCP_AUTH_SCHEMES:
            raise BadRequestError(
                "User-created MCP services only support none/static_headers auth; user_api_key and service_account involve platform credentials, please contact an administrator"
            )
        return scheme

    @staticmethod
    def _user_a2a_auth_scheme(value: str) -> A2AAuthScheme:
        scheme = _parse_enum(A2AAuthScheme, value or A2AAuthScheme.NONE.value, "A2A鉴权策略")
        if scheme not in _USER_A2A_AUTH_SCHEMES:
            raise BadRequestError(
                "A user-created A2A service must configure outbound auth, allowed values: static_headers/bearer_token/api_key"
            )
        return scheme

    @staticmethod
    async def _validate_user_mcp_config(config: MCPServerConfig) -> None:
        """用户自建MCP校验: URL/凭证/配额护栏"""
        await _validate_outbound_url(str(config.url or ""))
        if config.auth_scheme == MCPServerAuthScheme.STATIC_HEADERS and not config.headers:
            raise BadRequestError("static_headers auth requires the headers credential")
        settings = get_settings()
        max_timeout = min(
            settings.user_service_max_invoke_timeout_seconds, settings.mcp_invoke_timeout_seconds,
        )
        if config.invoke_timeout is not None and config.invoke_timeout > max_timeout:
            raise BadRequestError(localized("The per-call timeout cannot exceed {max_timeout} seconds", max_timeout=max_timeout))
        max_concurrency = min(
            settings.user_service_max_concurrency, settings.mcp_max_concurrency,
        )
        if config.max_concurrency is not None and config.max_concurrency > max_concurrency:
            raise BadRequestError(localized("The per-service concurrency limit cannot exceed {max_concurrency}", max_concurrency=max_concurrency))

    @staticmethod
    async def _validate_user_a2a_config(config: A2AServerConfig) -> None:
        """用户自建A2A校验: URL + 非none鉴权硬前置 + 凭证完整性"""
        await _validate_outbound_url(str(config.base_url or ""))
        if config.auth_scheme == A2AAuthScheme.NONE:
            raise BadRequestError("A user-created A2A service must configure outbound auth, anonymous delegation is not allowed")
        reason = a2a_auth_block_reason(config)
        if reason:
            raise BadRequestError(reason)

    # ==================== 响应组装(脱敏) ====================

    @staticmethod
    def _mcp_item(name: str, config: MCPServerConfig) -> UserMCPServerItem:
        auth_configured = bool(config.headers) if (
            config.auth_scheme == MCPServerAuthScheme.STATIC_HEADERS
        ) else False
        return UserMCPServerItem(
            server_name=name,
            transport=config.transport.value,
            enabled=config.enabled,
            description=config.description,
            url=config.url,
            auth_scheme=config.auth_scheme.value,
            auth_configured=auth_configured,
            auth_token_header=config.auth_token_header,
            headers_masked=mask_headers(config.headers),
            invoke_timeout=config.invoke_timeout,
            max_concurrency=config.max_concurrency,
        )

    @staticmethod
    def _a2a_item(config: A2AServerConfig) -> UserA2AServerItem:
        hostname = urlparse(config.base_url).hostname or ""
        return UserA2AServerItem(
            id=config.id,
            base_url=config.base_url,
            name=hostname or config.id,
            description=None,
            enabled=config.enabled,
            auth_scheme=config.auth_scheme.value,
            auth_configured=a2a_auth_block_reason(config) is None,
            auth_token_header=config.auth_token_header,
            auth_config_masked=mask_auth_config(config.auth_scheme, config.auth_config),
        )