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

"""权限与授权仓储端口。

抽象 MCP/A2A 服务授权关系的读写与批量查询。
"""
from typing import Protocol, List, Dict, Optional


class PermissionRepository(Protocol):
    """用户MCP/A2A平台权限仓库协议

    仅管理平台MCP/A2A(category=platform)的授权关系。
    系统MCP/A2A(category=system)无需权限记录。
    """

    # ===== MCP权限 =====
    async def get_user_mcp_permissions(self, user_id: str) -> List[str]:
        """查询用户 MCP 权限

        Args:
            user_id: 用户 ID
        """
        ...
    async def set_user_mcp_permissions(self, user_id: str, mcp_server_names: List[str]) -> None:
        """更新用户 MCP 权限

        Args:
            user_id: 用户 ID
            mcp_server_names: 参数
        """
        ...
    async def get_mcp_authorized_users(self, mcp_server_name: str) -> List[str]:
        """获取MCP 已授权用户

        Args:
            mcp_server_name: MCP 服务端名称
        """
        ...
    async def get_bulk_mcp_permissions(self, user_ids: List[str]) -> Dict[str, List[str]]:
        """批量查询 MCP 权限

        Args:
            user_ids: 用户 ID 列表
        """
        ...

    # ===== MCP个人API Key(B模式: 管理员分配MCP时统一配置) =====
    async def get_user_mcp_api_key(self, user_id: str, mcp_server_name: str) -> Optional[str]:
        """获取用户 MCP API 键

        Args:
            user_id: 用户 ID
            mcp_server_name: MCP 服务端名称
        """
        ...
    async def get_user_mcp_api_keys_configured(self, user_id: str) -> Dict[str, bool]:
        """获取用户 MCP API 密钥配置状态

        Args:
            user_id: 用户 ID
        """
        ...
    async def upsert_user_mcp_api_key(self, user_id: str, mcp_server_name: str, api_key: str) -> None:
        """创建或更新用户 MCP API 键

        Args:
            user_id: 用户 ID
            mcp_server_name: MCP 服务端名称
            api_key: API 密钥
        """
        ...
    async def delete_user_mcp_api_key(self, user_id: str, mcp_server_name: str) -> None:
        """删除用户 MCP API 键

        Args:
            user_id: 用户 ID
            mcp_server_name: MCP 服务端名称
        """
        ...

    # ===== A2A权限 =====
    async def get_user_a2a_permissions(self, user_id: str) -> List[str]:
        """查询用户 A2A 权限

        Args:
            user_id: 用户 ID
        """
        ...
    async def set_user_a2a_permissions(self, user_id: str, a2a_server_ids: List[str]) -> None:
        """更新用户 A2A 权限

        Args:
            user_id: 用户 ID
            a2a_server_ids: 参数
        """
        ...
    async def get_a2a_authorized_users(self, a2a_server_id: str) -> List[str]:
        """获取A2A 已授权用户

        Args:
            a2a_server_id: A2A 服务端 ID
        """
        ...
    async def get_bulk_a2a_permissions(self, user_ids: List[str]) -> Dict[str, List[str]]:
        """批量查询 A2A 权限

        Args:
            user_ids: 用户 ID 列表
        """
        ...