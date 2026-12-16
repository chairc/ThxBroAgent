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

"""legacy A2A -> Bot 投影规则（纯函数）

回填与影子 diff 共用同一套规则，避免"迁移写入"与"差异校验"两套口径。
规则一经发布即视为冻结：迁移文件也会引用这里的确定性函数。
"""
import hashlib
import uuid
from typing import Any, Dict

from app.domain.app_config.models.app_config import A2AServerConfig
from app.domain.bots.models.bot import BotStatus, BotTransport, BotVisibility


def legacy_bot_id(a2a_server_id: str) -> str:
    """由 A2A 服务 ID 派生存量 Bot ID

    Args:
        a2a_server_id: A2A 服务 ID

    Returns:
        str: Bot ID
    """
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"a2a:{a2a_server_id}"))


def legacy_version_id(a2a_server_id: str) -> str:
    """由 A2A 服务 ID 派生存量版本 ID

    Args:
        a2a_server_id: A2A 服务 ID

    Returns:
        str: 版本 ID
    """
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"a2a:{a2a_server_id}:v1"))


def legacy_slug(a2a_server_id: str) -> str:
    """由 A2A 服务 ID 派生存量 slug

    Args:
        a2a_server_id: A2A 服务 ID

    Returns:
        str: slug
    """
    digest = hashlib.md5(a2a_server_id.encode("utf-8")).hexdigest()[:8]
    return f"legacy-{digest}"


def legacy_name(server: A2AServerConfig) -> str:
    """由 A2A 服务配置派生存量名称

    Args:
        server: A2A 服务配置

    Returns:
        str: 名称
    """
    return (server.platform_name or "").strip() or f"A2A {server.id}"


def legacy_visibility(server: A2AServerConfig) -> str:
    """由 A2A 服务配置派生可见性

    Args:
        server: A2A 服务配置

    Returns:
        str: 可见性
    """
    if server.owner_user_id:
        return BotVisibility.PRIVATE.value
    if (server.category or "").strip().lower() == "system":
        return BotVisibility.PUBLIC.value
    return BotVisibility.TEAM.value


def legacy_status(server: A2AServerConfig) -> str:
    """由 A2A 服务配置派生状态

    Args:
        server: A2A 服务配置

    Returns:
        str: 状态
    """
    return BotStatus.ACTIVE.value if server.enabled else BotStatus.DISABLED.value


def build_legacy_bot_values(server: A2AServerConfig) -> Dict[str, Any]:
    """构建存量 Bot 的字段值

    Args:
        server: A2A 服务配置

    Returns:
        dict: 字段值
    """
    return {
        "id": legacy_bot_id(server.id),
        "slug": legacy_slug(server.id),
        "name": legacy_name(server),
        "description": "",
        "avatar_url": None,
        "owner_user_id": server.owner_user_id,
        "transport": BotTransport.REMOTE_A2A.value,
        "a2a_server_id": server.id,
        "visibility": legacy_visibility(server),
        "status": legacy_status(server),
        "active_version_id": legacy_version_id(server.id),
        "capabilities": {},
        "metadata_": {
            "legacy": True,
            "legacy_category": server.category,
            "legacy_base_url": server.base_url,
        },
    }


def build_legacy_version_values(server: A2AServerConfig) -> Dict[str, Any]:
    """构建存量 Bot 版本的字段值

    Args:
        server: A2A 服务配置

    Returns:
        dict: 字段值
    """
    return {
        "id": legacy_version_id(server.id),
        "bot_id": legacy_bot_id(server.id),
        "version_no": 1,
        "status": "published",
        "config": {
            "legacy": True,
            "transport": BotTransport.REMOTE_A2A.value,
            "a2a_server_id": server.id,
        },
        "card_json": {
            "name": legacy_name(server),
            "description": "",
            "url": server.base_url,
        },
        "rollout_percent": 0,
        "created_by": "system",
        "published_by": "system",
    }
