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

"""A2A Agent Card 生成 Mixin。

能力声明与 `BotRuntimeProfile` 同源生成，不可用与不存在统一 404。
"""
from __future__ import annotations

import logging
from typing import Any, Dict

from app.application.a2a.base import (
    A2AInboundError,
    _HMAC_SIGNATURE_LABEL,
)
from app.core.config import get_settings
from app.domain.a2a.models.a2a_inbound import A2AInboundClientStatus
from app.domain.bots.models.bot import BotStatus
from app.domain.bots.models.bot_runtime import BotRuntimeProfile

logger = logging.getLogger(__name__)


class A2ACardMixin:
    """Agent Card 发现入口"""

    async def get_agent_card(self, slug: str, base_url: str) -> Dict[str, Any]:
        """生成 Agent Card（能力声明与执行配置同源）

        Args:
            slug: 标识
            base_url: 基础 URL
        """
        async with self._uow_factory() as uow:
            bot = await uow.bot.get_by_slug(slug)
            if bot is None or bot.status is not BotStatus.ACTIVE:
                raise self._bot_not_found()
            try:
                version = await self._load_runnable_version(uow, bot)
            except A2AInboundError as exc:
                # Card 是公开发现入口：不可用与不存在统一 404
                raise self._bot_not_found() from exc
            clients = await uow.a2a_inbound.list_clients(bot.id)

        try:
            profile = BotRuntimeProfile.from_records(bot, version)
        except ValueError as exc:
            logger.warning("Bot[%s] invalid inbound Card config: %s", bot.id, exc)
            raise self._bot_not_found() from exc

        active_schemes = sorted({
            client.scheme.value
            for client in clients
            if client.status is A2AInboundClientStatus.ACTIVE
        })
        settings = get_settings()
        config = profile.config
        model_name = config.model.name.strip()
        tool_policy = config.tool_policy

        return {
            "protocolVersion": "0.2.0",
            "name": bot.name,
            "description": bot.description or "",
            "url": f"{base_url.rstrip('/')}/api/a2a/bots/{bot.slug}",
            "version": str(version.version_no),
            "capabilities": {
                "streaming": False,
                "pushNotifications": False,
                "stateTransitionHistory": True,
            },
            "defaultInputModes": ["text/plain"],
            "defaultOutputModes": ["text/plain"],
            # 技能严格来自版本配置，不做名称美化或额外声明
            "skills": [
                {
                    "id": skill_id,
                    "name": skill_id,
                    "description": "",
                    "inputModes": ["text/plain"],
                    "outputModes": ["text/plain"],
                }
                for skill_id in config.skill_ids
            ],
            "securitySchemes": {
                "bearer": {"type": "http", "scheme": "bearer"},
                "api_key": {
                    "type": "apiKey", "in": "header", "name": "X-API-Key",
                },
                "hmac": {
                    "type": "apiKey",
                    "in": "header",
                    "name": "X-A2A-Signature",
                    "description": (
                        f"{_HMAC_SIGNATURE_LABEL}; the signature string is "
                        "timestamp.METHOD.path.sha256(body), and the key is sha256(secret)"
                    ),
                },
            },
            "security": [{"bearer": []}, {"api_key": []}, {"hmac": []}],
            "x-bot": {
                "slug": bot.slug,
                "bot_id": bot.id,
                "bot_version_id": version.id,
                "version_no": version.version_no,
                "model": {
                    "name": model_name or None,
                    "source": "bot_version" if model_name else "deployment_default",
                },
                "skills": list(config.skill_ids),
                "tool_policy": {
                    "allow": list(tool_policy.allow),
                    "deny": list(tool_policy.deny),
                    "max_effect": tool_policy.max_effect,
                    "allowlist_enforced": bool(tool_policy.allow),
                    "enforcement": (
                        "explicit_allowlist" if tool_policy.allow
                        else "deployment_default"
                    ),
                },
                "memory": {"scope": config.memory.scope},
                "limits": {
                    "max_iterations": config.limits.max_iterations,
                    "max_members": config.limits.max_members,
                    "max_body_bytes": settings.a2a_inbound_max_body_bytes,
                    "max_concurrent_tasks": (
                        settings.a2a_inbound_max_concurrent_tasks
                    ),
                    "rate_limit_per_minute": (
                        settings.a2a_inbound_rate_limit_per_minute
                    ),
                    "task_timeout_seconds": (
                        settings.a2a_inbound_task_timeout_seconds
                    ),
                    "task_retention_days": (
                        settings.a2a_inbound_task_retention_days
                    ),
                },
                "task_protocol": {
                    "send": f"/api/a2a/bots/{bot.slug}/message/send",
                    "get": f"/api/a2a/bots/{bot.slug}/tasks/get",
                },
                "inbound_clients": {
                    "active": len([
                        c for c in clients
                        if c.status is A2AInboundClientStatus.ACTIVE
                    ]),
                    "schemes": active_schemes,
                },
            },
        }
