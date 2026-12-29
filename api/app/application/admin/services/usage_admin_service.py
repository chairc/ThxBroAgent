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

"""用量子服务：服务用量列表与逐用户 MCP/A2A 启停。"""
from app.application.admin.models import AdminUserServiceEnabledResponse, PaginationMeta, UserServiceUsageItem
from app.application.errors.exceptions import BadRequestError, NotFoundError
from app.domain.agents.tools.a2a_auth import a2a_auth_block_reason
from app.domain.app_config.models.app_config import MCPServerAuthScheme
from app.domain.ports.runtime.providers import invalidate_user_tool_config
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse
from app.application.admin.base import AdminSubService, logger
from app.core.i18n import localized


class UsageAdminService(AdminSubService):
    """用量子服务：服务用量列表与逐用户 MCP/A2A 启停。"""

    # ==================== 用户自建服务使用情况(管理端) ====================

    async def list_user_service_usage(
            self,
            kind: str,
            page: int = 1,
            page_size: int = 20,
            search: Optional[str] = None,
            owner_user_id: Optional[str] = None,
    ) -> Tuple[List[UserServiceUsageItem], PaginationMeta]:
        """分页查看用户自建MCP/A2A服务及调用健康

        调用/失败数据复用MCP连接注册表的本副本快照(跨副本聚合看Prometheus);
        A2A暂无per-server指标,对应字段留空。

        Args:
            kind: 类别
            page: 页码
            page_size: 每页数量
            search: 搜索
            owner_user_id: 所有者用户 ID
        """
        if kind not in ("mcp", "a2a"):
            raise BadRequestError("Unsupported query type, only mcp/a2a are supported")
        page = max(1, page)
        page_size = max(1, min(page_size, 100))
        offset = (page - 1) * page_size

        async with self._uow_factory() as uow:
            if kind == "mcp":
                entries, total = await uow.mcp_server.get_owned_paginated(
                    offset, page_size, search, owner_user_id,
                )
                from app.domain.agents.tools.mcp_runtime.registry import get_mcp_connection_registry

                names = [entry.server_name for entry in entries]
                snapshots = {
                    item["server_name"]: item
                    for item in get_mcp_connection_registry().health_snapshot(names)
                } if names else {}
                items = [
                    self._mcp_usage_item(entry, snapshots.get(entry.server_name, {}))
                    for entry in entries
                ]
            else:
                # A2A无平台管理域概念,管理员可查看全部用户自建A2A配置
                entries, total = await uow.a2a_server.get_owned_paginated(
                    offset, page_size, search, owner_user_id,
                )
                items = [self._a2a_usage_item(entry) for entry in entries]

        total_pages = (total + page_size - 1) // page_size if page_size else 0
        return items, PaginationMeta(
            page=page, page_size=page_size, total=total, total_pages=total_pages,
        )

    @staticmethod
    def _mcp_usage_item(entry, snapshot: Dict[str, Any]) -> UserServiceUsageItem:
        """组装MCP使用情况条目(MCP复用连接注册表健康快照)"""
        config = entry.config
        auth_configured = bool(config.headers) if (
            config.auth_scheme == MCPServerAuthScheme.STATIC_HEADERS
        ) else False
        return UserServiceUsageItem(
            kind="mcp",
            resource_id=entry.server_name,
            display_name=config.description or entry.server_name,
            base_url=UsageAdminService._mask_endpoint(config.url),
            owner_user_id=entry.owner_user_id,
            owner_username=entry.owner_username,
            owner_display_name=entry.owner_display_name,
            enabled=config.enabled,
            auth_scheme=config.auth_scheme.value,
            auth_configured=auth_configured,
            invoke_timeout=config.invoke_timeout,
            max_concurrency=config.max_concurrency,
            health_state=snapshot.get("state"),
            calls_total=snapshot.get("calls_total"),
            calls_failed=snapshot.get("calls_failed"),
            success_rate=snapshot.get("success_rate"),
            last_ok_at=snapshot.get("last_ok_at"),
            last_failure_at=snapshot.get("last_failure_at"),
            last_failure_message=snapshot.get("last_failure_message"),
        )

    @staticmethod
    def _mask_endpoint(url: Optional[str]) -> Optional[str]:
        """管理员视角只展示 scheme+host(+port)，隐藏 path/query/userinfo 中的凭证"""
        if not url:
            return url
        parsed = urlparse(url)
        if not parsed.scheme or not parsed.hostname:
            return "***"
        masked = f"{parsed.scheme}://{parsed.hostname}"
        if parsed.port:
            masked += f":{parsed.port}"
        if parsed.path and parsed.path != "/":
            masked += "/***"
        if parsed.query:
            masked += "?***"
        return masked

    @staticmethod
    def _a2a_usage_item(entry) -> UserServiceUsageItem:
        """组装A2A使用情况条目(A2A无per-server指标,保留配置与鉴权可委派状态)"""
        config = entry.config
        return UserServiceUsageItem(
            kind="a2a",
            resource_id=config.id,
            display_name=urlparse(config.base_url).hostname or config.id,
            base_url=UsageAdminService._mask_endpoint(config.base_url),
            owner_user_id=entry.owner_user_id,
            owner_username=entry.owner_username,
            owner_display_name=entry.owner_display_name,
            enabled=config.enabled,
            auth_scheme=config.auth_scheme.value,
            auth_configured=a2a_auth_block_reason(config) is None,
        )

    # ==================== 用户自建服务启停(管理端) ====================

    async def set_user_mcp_server_enabled(
            self, server_name: str, enabled: bool, operator_id: Optional[str] = None,
    ) -> AdminUserServiceEnabledResponse:
        """管理员启用/禁用用户自建MCP服务

        仅对 owner_user_id 非空的用户自建配置生效(平台配置走原管理接口);
        只改 enabled 位, 不回显/记录任何凭证字段。

        Args:
            server_name: 服务端名称
            enabled: 是否启用
            operator_id: 操作者 ID
        """
        async with self._uow_factory() as uow:
            config = await uow.mcp_server.get_by_name(server_name)
            if not config:
                raise NotFoundError(localized("MCP service [{server_name}] not found", server_name=server_name))
            owner_user_id = config.owner_user_id
            if not owner_user_id:
                raise BadRequestError("Use the original admin endpoints for platform services")
            config.enabled = enabled
            await uow.mcp_server.save(config, server_name)
        # 仅影响该用户工具快照(与用户自建配置启停口径一致)
        await invalidate_user_tool_config(owner_user_id)
        logger.info(
            "admin_audit action=disable_user_service kind=mcp operator=%s target=%s owner=%s enabled=%s",
            operator_id, server_name, owner_user_id, enabled,
        )
        return AdminUserServiceEnabledResponse(
            id=server_name,
            name=config.description or server_name,
            enabled=enabled,
            owner_user_id=owner_user_id,
        )

    async def set_user_a2a_server_enabled(
            self, server_id: str, enabled: bool, operator_id: Optional[str] = None,
    ) -> AdminUserServiceEnabledResponse:
        """管理员启用/禁用用户自建A2A服务

        仅对 owner_user_id 非空的用户自建配置生效(平台配置走原管理接口);
        只改 enabled 位, 不回显/记录任何凭证字段。

        Args:
            server_id: 服务端 ID
            enabled: 是否启用
            operator_id: 操作者 ID
        """
        async with self._uow_factory() as uow:
            config = await uow.a2a_server.get_by_id(server_id)
            if not config:
                raise NotFoundError(localized("A2A service [{server_id}] not found", server_id=server_id))
            owner_user_id = config.owner_user_id
            if not owner_user_id:
                raise BadRequestError("Use the original admin endpoints for platform services")
            config.enabled = enabled
            await uow.a2a_server.save(config)
        await invalidate_user_tool_config(owner_user_id)
        logger.info(
            "admin_audit action=disable_user_service kind=a2a operator=%s target=%s owner=%s enabled=%s",
            operator_id, server_id, owner_user_id, enabled,
        )
        return AdminUserServiceEnabledResponse(
            id=config.id or server_id,
            name=urlparse(config.base_url).hostname or (config.id or server_id),
            enabled=enabled,
            owner_user_id=owner_user_id,
        )
