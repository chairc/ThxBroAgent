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

"""A2A 入站凭证管理 Mixin。

承载凭证签发（明文仅返回一次、落库仅哈希）、列表、吊销与管理权限校验。
"""
from __future__ import annotations

import secrets
from typing import List, Tuple

from app.application.a2a.a2a_shared import (
    _TOKEN_SEPARATOR,
    _role_value,
    _sha256_hex,
    audit_logger,
)
from app.application.bots.registry.service import can_manage_bot
from app.application.errors.exceptions import ForbiddenError, NotFoundError
from app.core.timeutil import utc_now
from app.domain.a2a.models.a2a_inbound import (
    A2AInboundClient,
    A2AInboundClientStatus,
    A2AInboundScheme,
)
from app.domain.bots.models.bot import BotDescriptor
from app.domain.identity.models.user import User


class A2ACredentialMixin:
    """入站凭证管理入口"""

    async def issue_client(
            self,
            user: User,
            bot_id: str,
            name: str,
            scheme: A2AInboundScheme,
    ) -> Tuple[A2AInboundClient, str]:
        """下发凭证；明文只在本方法返回值中出现一次

        Args:
            user: 用户对象
            bot_id: 机器人 ID
            name: 名称
            scheme: 认证方案
        """
        await self._require_manage(user, bot_id)
        key_id = secrets.token_hex(8)
        secret = secrets.token_urlsafe(32)
        created_at = utc_now()
        client = A2AInboundClient(
            id=secrets.token_hex(16),
            bot_id=bot_id,
            name=(name or "").strip()[:128],
            scheme=scheme,
            key_id=key_id,
            status=A2AInboundClientStatus.ACTIVE,
            created_by=user.id,
            created_at=created_at,
        )
        async with self._uow_factory() as uow:
            await uow.a2a_inbound.create_client({
                "id": client.id,
                "bot_id": bot_id,
                "name": client.name,
                "scheme": scheme.value,
                "key_id": key_id,
                "secret_hash": _sha256_hex(secret),
                "status": A2AInboundClientStatus.ACTIVE.value,
                "created_by": user.id,
                "created_at": created_at,
            })
        audit_logger.info(
            "bot_audit actor=%s action=a2a_client_issue bot=%s client=%s scheme=%s",
            user.id, bot_id, client.id, scheme.value,
        )
        return client, f"{key_id}{_TOKEN_SEPARATOR}{secret}"

    async def list_clients(self, user: User, bot_id: str) -> List[A2AInboundClient]:
        """列出客户端

        Args:
            user: 用户对象
            bot_id: 机器人 ID
        """
        await self._require_manage(user, bot_id)
        async with self._uow_factory() as uow:
            return await uow.a2a_inbound.list_clients(bot_id)

    async def revoke_client(
            self,
            user: User,
            bot_id: str,
            client_id: str,
    ) -> None:
        """吊销客户端

        Args:
            user: 用户对象
            bot_id: 机器人 ID
            client_id: 客户端 ID
        """
        await self._require_manage(user, bot_id)
        async with self._uow_factory() as uow:
            revoked = await uow.a2a_inbound.revoke_client(
                bot_id, client_id, utc_now(),
            )
        if not revoked:
            raise NotFoundError("The credential does not exist or has been revoked")
        audit_logger.info(
            "bot_audit actor=%s action=a2a_client_revoke bot=%s client=%s",
            user.id, bot_id, client_id,
        )

    async def _require_manage(self, user: User, bot_id: str) -> BotDescriptor:
        async with self._uow_factory() as uow:
            bot = await uow.bot.get_any(bot_id)
            if bot is None:
                raise NotFoundError("Bot not found")
            grants = await uow.bot.list_grants(bot_id)
        if not can_manage_bot(
                bot, user.id, _role_value(user), grants,
        ):
            raise ForbiddenError(
                "You cannot manage the inbound credentials of this Bot: only the owner or members with manage authorization can; contact the owner for authorization or contact a super administrator",
            )
        return bot
