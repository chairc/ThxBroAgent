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

"""文件库共享与外链 Mixin。

承载 Agent 写授权、站内共享管理、外链创建/撤销/解析与公开下载，
保持所有者校验、密码校验、有效期与 Redis 限流降级语义。
"""
from __future__ import annotations

import logging
import secrets
from datetime import datetime
from typing import BinaryIO, List, Optional, Tuple

from app.application.drive.library.normalization import (
    PUBLIC_LINK_RATE_LIMIT_PER_MINUTE,
    normalize_utc,
)
from app.application.errors.exceptions import (
    BadRequestError,
    ForbiddenError,
    NotFoundError,
    ServiceUnavailableError,
    TooManyRequestsError,
)
from app.core.i18n import localized
from app.core.security import hash_password, verify_password
from app.domain.drive.models.drive import (
    PERMISSION_EDITOR,
    SHARE_PERMISSIONS,
    DriveEntry,
    DriveShare,
    DriveShareLink,
)
from app.domain.drive.services.write_grants import grant_agent_write as write_agent_grant
from app.domain.files.models.file import File
from app.domain.ports.runtime.providers import get_redis

logger = logging.getLogger(__name__)


class DriveSharingMixin:
    """文件库共享、Agent 写授权与外链"""

    async def grant_agent_write(
            self, user_id: str, entry_id: str, session_id: str,
    ) -> None:
        """授权 Agent 在本会话内写入指定文件

        Args:
            user_id: 当前用户
            entry_id: 节点 ID
            session_id: 会话 ID
        """
        async with self._uow_factory() as uow:
            await self._require_entry_permission(uow, user_id, entry_id, PERMISSION_EDITOR)
        if not await write_agent_grant(session_id, entry_id):
            raise ServiceUnavailableError(
                localized("The write grant service is unavailable")
            )

    async def list_shares(self, user_id: str, entry_id: str) -> List[DriveShare]:
        """列出节点的站内共享(仅所有者)

        Args:
            user_id: 当前用户
            entry_id: 节点 ID
        """
        async with self._uow_factory() as uow:
            await self._require_owner(uow, user_id, entry_id)
            return await uow.drive.list_shares(entry_id)

    async def add_share(
            self,
            user_id: str,
            entry_id: str,
            grantee_user_id: str,
            permission: str,
    ) -> DriveShare:
        """新增或更新站内共享(仅所有者)

        Args:
            user_id: 当前用户
            entry_id: 节点 ID
            grantee_user_id: 被授权用户
            permission: viewer / editor
        """
        if permission not in SHARE_PERMISSIONS:
            raise BadRequestError(
                localized("Unsupported share permission: {permission}", permission=permission)
            )
        if grantee_user_id == user_id:
            raise BadRequestError(localized("You cannot share an entry with yourself"))

        async with self._uow_factory() as uow:
            await self._require_owner(uow, user_id, entry_id)
            grantee = await uow.user.get_by_id(grantee_user_id)
            if grantee is None:
                raise NotFoundError(
                    localized("User [{user_id}] not found", user_id=grantee_user_id)
                )
            share = DriveShare(
                entry_id=entry_id,
                grantee_user_id=grantee_user_id,
                permission=permission,
                created_by=user_id,
            )
            await uow.drive.save_share(share)
            return share

    async def remove_share(
            self, user_id: str, entry_id: str, grantee_user_id: str,
    ) -> None:
        """移除站内共享(仅所有者)

        Args:
            user_id: 当前用户
            entry_id: 节点 ID
            grantee_user_id: 被授权用户
        """
        async with self._uow_factory() as uow:
            await self._require_owner(uow, user_id, entry_id)
            await uow.drive.delete_share(entry_id, grantee_user_id)

    async def create_share_link(
            self,
            user_id: str,
            entry_id: str,
            expires_at: Optional[datetime] = None,
            password: str = "",
    ) -> DriveShareLink:
        """创建外链分享(仅所有者，仅单文件只读)

        Args:
            user_id: 当前用户
            entry_id: 节点 ID
            expires_at: 过期时间(null=永久)
            password: 访问密码(空=无密码)
        """
        if expires_at is not None:
            normalized_expiry = normalize_utc(expires_at)
            if normalized_expiry <= datetime.now():
                raise BadRequestError(
                    localized("The expiration time must be in the future")
                )
        async with self._uow_factory() as uow:
            entry = await self._require_owner(uow, user_id, entry_id)
            if entry.is_folder:
                raise BadRequestError(localized("Only files can be shared externally"))
            link = DriveShareLink(
                entry_id=entry_id,
                token=secrets.token_urlsafe(32),
                expires_at=normalize_utc(expires_at) if expires_at else None,
                password_hash=hash_password(password) if password else "",
                created_by=user_id,
            )
            await uow.drive.save_share_link(link)
            return link

    async def list_share_links(self, user_id: str, entry_id: str) -> List[DriveShareLink]:
        """列出节点的外链(仅所有者)

        Args:
            user_id: 当前用户
            entry_id: 节点 ID
        """
        async with self._uow_factory() as uow:
            await self._require_owner(uow, user_id, entry_id)
            return await uow.drive.list_share_links(entry_id)

    async def revoke_share_link(self, user_id: str, link_id: str) -> None:
        """撤销外链(仅所有者)

        Args:
            user_id: 当前用户
            link_id: 外链 ID
        """
        async with self._uow_factory() as uow:
            link = await uow.drive.get_share_link(link_id)
            if link is None:
                raise NotFoundError(localized("The share link does not exist"))
            await self._require_owner(uow, user_id, link.entry_id)
            await uow.drive.revoke_share_link(link_id)

    async def resolve_public_link(
            self,
            token: str,
            password: str = "",
            client_ip: str = "",
    ) -> Tuple[DriveShareLink, DriveEntry]:
        """解析外链并校验有效期、密码与限流

        Args:
            token: 外链令牌
            password: 访问密码
            client_ip: 客户端 IP(限流维度)
        """
        await self._enforce_public_rate_limit(token, client_ip)
        async with self._uow_factory() as uow:
            link = await uow.drive.get_share_link_by_token(token)
            if link is None or not link.is_active:
                raise NotFoundError(localized("The share link is invalid or expired"))
            if link.password_hash and not verify_password(
                    password or "", link.password_hash,
            ):
                raise ForbiddenError(localized("The share link password is incorrect"))
            entry = await uow.drive.get_entry(link.entry_id)
            if entry is None or entry.is_folder:
                raise NotFoundError(localized("The share link is invalid or expired"))
            return link, entry

    async def download_public(
            self,
            token: str,
            password: str = "",
            client_ip: str = "",
    ) -> Tuple[BinaryIO, File]:
        """通过外链下载文件

        Args:
            token: 外链令牌
            password: 访问密码
            client_ip: 客户端 IP
        """
        _, entry = await self.resolve_public_link(token, password, client_ip)
        if entry.file_id:
            return await self._file_storage.download_file(entry.file_id)
        async with self._uow_factory() as uow:
            current = await uow.drive.get_entry(entry.id)
            if current is None:
                raise NotFoundError(localized("The share link is invalid or expired"))
            snapshot = await self._create_text_snapshot(uow, current)
        return await self._file_storage.download_file(snapshot.id)

    async def _enforce_public_rate_limit(self, token: str, client_ip: str) -> None:
        """外链公开访问限流(Redis 固定窗口；Redis 异常时降级放行)"""
        try:
            client = get_redis().client
            key = f"drive:share_link:{token}:{client_ip or 'unknown'}"
            count = await client.incr(key)
            if int(count) == 1:
                await client.expire(key, 60)
            if int(count) > PUBLIC_LINK_RATE_LIMIT_PER_MINUTE:
                raise TooManyRequestsError(
                    localized("Too many requests, please try again later")
                )
        except TooManyRequestsError:
            raise
        except Exception as e:
            logger.warning(f"Drive share link rate limit degraded: token={token[:8]}..., error={e}")
