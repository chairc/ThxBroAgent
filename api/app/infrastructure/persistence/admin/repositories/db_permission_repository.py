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

"""用户MCP/A2A平台权限PostgreSQL仓库实现"""
import logging
from typing import List, Dict, Optional

from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.persistence.admin.models.permission import (
    UserMcpPermissionModel,
    UserMcpApiKeyModel,
    UserA2aPermissionModel,
)
from app.infrastructure.security.credential_cipher import (
    decrypt_secret_value,
    encrypt_secret_value,
)

logger = logging.getLogger(__name__)


class DBPermissionRepository:
    """基于PostgreSQL的用户MCP/A2A平台权限仓库实现"""

    def __init__(self, db_session: AsyncSession) -> None:
        self._session = db_session

    # ===== MCP权限 =====

    async def get_user_mcp_permissions(self, user_id: str) -> List[str]:
        """查询用户 MCP 权限

        Args:
            user_id: 用户 ID
        """
        stmt = select(UserMcpPermissionModel.mcp_server_name).where(
            UserMcpPermissionModel.user_id == user_id
        )
        result = await self._session.execute(stmt)
        return [row[0] for row in result.all()]

    async def set_user_mcp_permissions(
            self, user_id: str, mcp_server_names: List[str]
    ) -> None:
        """更新用户 MCP 权限

        Args:
            user_id: 用户 ID
            mcp_server_names: 参数
        """
        # 1.删除旧权限
        await self._session.execute(
            delete(UserMcpPermissionModel).where(
                UserMcpPermissionModel.user_id == user_id
            )
        )
        # 2.插入新权限
        for name in mcp_server_names:
            self._session.add(UserMcpPermissionModel(
                user_id=user_id, mcp_server_name=name,
            ))
        await self._session.flush()

    async def get_mcp_authorized_users(self, mcp_server_name: str) -> List[str]:
        """查询被授权 MCP 服务的用户

        Args:
            mcp_server_name: 参数
        """
        stmt = select(UserMcpPermissionModel.user_id).where(
            UserMcpPermissionModel.mcp_server_name == mcp_server_name
        )
        result = await self._session.execute(stmt)
        return [row[0] for row in result.all()]

    # ===== MCP个人API Key(B模式) =====

    async def get_user_mcp_api_key(self, user_id: str, mcp_server_name: str) -> Optional[str]:
        """查询用户 MCP API Key

        Args:
            user_id: 用户 ID
            mcp_server_name: 参数
        """
        stmt = select(UserMcpApiKeyModel.api_key).where(
            UserMcpApiKeyModel.user_id == user_id,
            UserMcpApiKeyModel.mcp_server_name == mcp_server_name,
        )
        result = await self._session.execute(stmt)
        row = result.first()
        # D6: 落库密文在此解密; 历史明文无前缀原样返回
        return decrypt_secret_value(row[0]) if row else None

    async def get_user_mcp_api_keys_configured(self, user_id: str) -> Dict[str, bool]:
        """查询用户已配置的 MCP Key

        Args:
            user_id: 用户 ID
        """
        stmt = select(UserMcpApiKeyModel.mcp_server_name).where(
            UserMcpApiKeyModel.user_id == user_id
        )
        result = await self._session.execute(stmt)
        return {row[0]: True for row in result.all()}

    async def upsert_user_mcp_api_key(self, user_id: str, mcp_server_name: str, api_key: str) -> None:
        """新增或更新用户 MCP API Key

        Args:
            user_id: 用户 ID
            mcp_server_name: 参数
            api_key: API Key
        """
        stmt = select(UserMcpApiKeyModel).where(
            UserMcpApiKeyModel.user_id == user_id,
            UserMcpApiKeyModel.mcp_server_name == mcp_server_name,
        )
        result = await self._session.execute(stmt)
        existing = result.scalar_one_or_none()
        encrypted = encrypt_secret_value(api_key)
        if existing:
            existing.api_key = encrypted
        else:
            self._session.add(UserMcpApiKeyModel(
                user_id=user_id, mcp_server_name=mcp_server_name, api_key=encrypted,
            ))
        await self._session.flush()

    async def delete_user_mcp_api_key(self, user_id: str, mcp_server_name: str) -> None:
        """删除用户 MCP API Key

        Args:
            user_id: 用户 ID
            mcp_server_name: 参数
        """
        await self._session.execute(
            delete(UserMcpApiKeyModel).where(
                UserMcpApiKeyModel.user_id == user_id,
                UserMcpApiKeyModel.mcp_server_name == mcp_server_name,
            )
        )
        await self._session.flush()

    async def get_bulk_mcp_permissions(self, user_ids: List[str]) -> Dict[str, List[str]]:
        """批量查询 MCP 权限

        Args:
            user_ids: 参数
        """
        if not user_ids:
            return {}
        stmt = select(
            UserMcpPermissionModel.user_id,
            UserMcpPermissionModel.mcp_server_name,
        ).where(UserMcpPermissionModel.user_id.in_(user_ids))
        result = await self._session.execute(stmt)
        mapping: Dict[str, List[str]] = {uid: [] for uid in user_ids}
        for row in result.all():
            mapping[row[0]].append(row[1])
        return mapping

    # ===== A2A权限 =====

    async def get_user_a2a_permissions(self, user_id: str) -> List[str]:
        """查询用户 A2A 权限

        Args:
            user_id: 用户 ID
        """
        stmt = select(UserA2aPermissionModel.a2a_server_id).where(
            UserA2aPermissionModel.user_id == user_id
        )
        result = await self._session.execute(stmt)
        return [row[0] for row in result.all()]

    async def set_user_a2a_permissions(
            self, user_id: str, a2a_server_ids: List[str]
    ) -> None:
        """更新用户 A2A 权限

        Args:
            user_id: 用户 ID
            a2a_server_ids: 参数
        """
        await self._session.execute(
            delete(UserA2aPermissionModel).where(
                UserA2aPermissionModel.user_id == user_id
            )
        )
        for sid in a2a_server_ids:
            self._session.add(UserA2aPermissionModel(
                user_id=user_id, a2a_server_id=sid,
            ))
        await self._session.flush()

    async def get_a2a_authorized_users(self, a2a_server_id: str) -> List[str]:
        """查询被授权 A2A 服务的用户

        Args:
            a2a_server_id: 参数
        """
        stmt = select(UserA2aPermissionModel.user_id).where(
            UserA2aPermissionModel.a2a_server_id == a2a_server_id
        )
        result = await self._session.execute(stmt)
        return [row[0] for row in result.all()]

    async def get_bulk_a2a_permissions(self, user_ids: List[str]) -> Dict[str, List[str]]:
        """批量查询 A2A 权限

        Args:
            user_ids: 参数
        """
        if not user_ids:
            return {}
        stmt = select(
            UserA2aPermissionModel.user_id,
            UserA2aPermissionModel.a2a_server_id,
        ).where(UserA2aPermissionModel.user_id.in_(user_ids))
        result = await self._session.execute(stmt)
        mapping: Dict[str, List[str]] = {uid: [] for uid in user_ids}
        for row in result.all():
            mapping[row[0]].append(row[1])
        return mapping
