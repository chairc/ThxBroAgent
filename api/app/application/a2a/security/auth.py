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

"""A2A 入站服务来源认证 Mixin。

承载请求头凭证解析、Bearer/API Key/HMAC 校验、目标 Bot 归属与可运行版本复核，
保持原错误码、响应状态与防枚举语义。
"""
from __future__ import annotations

import hashlib
import hmac
import time
from typing import Dict, Tuple

from app.application.a2a.base import (
    A2AInboundError,
    InboundIdentity,
    _PINNABLE_VERSION_STATUS,
    _TOKEN_SEPARATOR,
    _constant_time_equal,
    _sha256_hex,
)
from app.core.i18n import localized
from app.core.config import get_settings
from app.core.timeutil import utc_now
from app.domain.a2a.models.a2a_inbound import (
    A2AInboundClient,
    A2AInboundClientStatus,
    A2AInboundScheme,
)
from app.domain.bots.models.bot import (
    BotDescriptor,
    BotTransport,
    BotVersionSnapshot,
)
from app.domain.ports.storage.uow import IUnitOfWork


class A2AAuthMixin:
    """入站来源认证与 Bot 版本校验"""

    async def _authenticate(
            self,
            slug: str,
            headers: Dict[str, str],
            method: str,
            path: str,
            raw_body: bytes,
    ) -> InboundIdentity:
        lowered = {key.lower(): value for key, value in (headers or {}).items()}
        key_id, secret, signature, timestamp = self._extract_credentials(lowered)
        if not key_id:
            raise A2AInboundError(
                401, "A2A_AUTH_MISSING", localized("Authentication credentials are missing"),
            )

        async with self._uow_factory() as uow:
            client = await uow.a2a_inbound.get_client_by_key_id(key_id)
            if client is None:
                # 与“凭证错误”同响应，避免枚举 key_id
                raise A2AInboundError(401, "A2A_AUTH_INVALID", localized("Authentication failed"))
            if client.status is A2AInboundClientStatus.REVOKED:
                raise A2AInboundError(
                    403, "A2A_CREDENTIAL_REVOKED", localized("Credential has been revoked"),
                )
            secret_hash = await uow.a2a_inbound.get_secret_hash(client.id)
            if not self._verify_credential(
                    client, secret_hash, secret, signature, timestamp,
                    method, path, raw_body,
            ):
                raise A2AInboundError(401, "A2A_AUTH_INVALID", localized("Authentication failed"))

            bot = await uow.bot.get_by_slug((slug or "").strip())
            if bot is None or bot.id != client.bot_id:
                # 鉴权通过但目标不属于该凭证：统一 403，不泄露 Bot 是否存在
                raise A2AInboundError(403, "A2A_FORBIDDEN", localized("You are not allowed to access this Bot"))
            if bot.transport is not BotTransport.LOCAL:
                raise A2AInboundError(403, "A2A_FORBIDDEN", localized("You are not allowed to access this Bot"))
            version = await self._load_runnable_version(uow, bot)
            await uow.a2a_inbound.touch_client(client.id, utc_now())

        return InboundIdentity(client=client, bot=bot, version=version)

    @staticmethod
    def _extract_credentials(
            headers: Dict[str, str],
    ) -> Tuple[str, str, str, str]:
        """从请求头提取 key_id / secret / signature / timestamp"""
        api_key = (headers.get("x-api-key") or "").strip()
        auth_header = (headers.get("authorization") or "").strip()
        bearer = ""
        if auth_header.lower().startswith("bearer "):
            bearer = auth_header[7:].strip()
        hmac_key_id = (headers.get("x-a2a-key-id") or "").strip()
        signature = (headers.get("x-a2a-signature") or "").strip()
        timestamp = (headers.get("x-a2a-timestamp") or "").strip()

        token = bearer or api_key
        if token:
            key_id, _, secret = token.partition(_TOKEN_SEPARATOR)
            return key_id.strip(), secret.strip(), "", ""
        if hmac_key_id and signature and timestamp:
            return hmac_key_id, "", signature, timestamp
        return "", "", "", ""

    def _verify_credential(
            self,
            client: A2AInboundClient,
            secret_hash: str,
            secret: str,
            signature: str,
            timestamp: str,
            method: str,
            path: str,
            raw_body: bytes,
    ) -> bool:
        if client.scheme in (A2AInboundScheme.BEARER, A2AInboundScheme.API_KEY):
            if not secret or not secret_hash:
                return False
            return _constant_time_equal(_sha256_hex(secret), secret_hash)
        if not signature or not timestamp or not secret_hash:
            return False
        now_ts = int(time.time())
        try:
            request_ts = int(timestamp)
        except ValueError:
            return False
        window = get_settings().a2a_inbound_hmac_window_seconds
        if abs(now_ts - request_ts) > window:
            raise A2AInboundError(
                401, "A2A_AUTH_EXPIRED",
                localized("Signature timestamp is outside the allowed window; sync your clock and retry"),
            )
        body_hash = hashlib.sha256(raw_body or b"").hexdigest()
        signing_string = (
            f"{timestamp}.{method.upper()}.{path}.{body_hash}"
        ).encode("utf-8")
        # HMAC 密钥 = sha256(secret)；服务端只持有该哈希，无明文
        expected = hmac.new(
            bytes.fromhex(secret_hash),
            signing_string,
            hashlib.sha256,
        ).hexdigest()
        return _constant_time_equal(expected, signature)

    @staticmethod
    def _bot_not_found() -> A2AInboundError:
        return A2AInboundError(404, "A2A_BOT_NOT_FOUND", localized("Bot does not exist or is unavailable"))

    @staticmethod
    async def _load_runnable_version(
            uow: IUnitOfWork,
            bot: BotDescriptor,
    ) -> BotVersionSnapshot:
        if not bot.active_version_id:
            raise A2AInboundError(
                403, "A2A_BOT_UNAVAILABLE", localized("Bot has no available version"),
            )
        version = await uow.bot.get_version(bot.active_version_id)
        if (
                version is None
                or version.bot_id != bot.id
                or version.status != _PINNABLE_VERSION_STATUS
        ):
            raise A2AInboundError(
                403, "A2A_BOT_UNAVAILABLE", localized("Bot has no available version"),
            )
        return version
