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

"""Bot 注册表领域模型（U1 只读目录）

本模块只描述身份与目录投影，不包含执行配置；执行期配置在 U2 由
`bot_versions.config` 解析，避免 U1 过早耦合运行路径。
"""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class BotTransport(str, Enum):
    """Bot 承载方式"""

    LOCAL = "local"
    REMOTE_A2A = "remote_a2a"


class BotVisibility(str, Enum):
    """Bot 可见性

    D7: team 映射到 role 维度——通过 `bot_acl(subject_type='role')` 共享给指定角色；
    未配置 role 授权时 team 等同 private。private 只认显式用户授权（subject_type='user'）。
    """

    PRIVATE = "private"
    TEAM = "team"
    PUBLIC = "public"


class BotStatus(str, Enum):
    """Bot 生命周期"""

    DRAFT = "draft"
    ACTIVE = "active"
    DISABLED = "disabled"
    ARCHIVED = "archived"


class BotAclGrant(BaseModel):
    """Bot ACL 授权项"""

    subject_type: str
    subject_id: str
    permission: str

    def matches(self, user_id: str, role: str) -> bool:
        """判断 Bot 可见性是否匹配用户

        Args:
            user_id: 用户 ID
            role: 用户角色

        Returns:
            bool: 匹配返回 True
        """
        if self.subject_type == "user":
            return self.subject_id == user_id
        if self.subject_type == "role":
            return self.subject_id == role
        return False


class BotDescriptor(BaseModel):
    """Bot 目录投影（不返回凭证与完整运行配置）"""

    id: str
    slug: str
    name: str
    description: str = ""
    avatar_url: Optional[str] = None
    owner_user_id: Optional[str] = None
    owner_username: Optional[str] = None
    owner_display_name: Optional[str] = None
    transport: BotTransport
    a2a_server_id: Optional[str] = None
    visibility: BotVisibility
    status: BotStatus
    active_version_id: Optional[str] = None
    capabilities: Dict[str, Any] = Field(default_factory=dict)
    metadata: Dict[str, Any] = Field(default_factory=dict)
    version_no: Optional[int] = None
    version_status: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    can_manage: bool = False
    can_admin_operate: bool = False


class BotVersionSnapshot(BaseModel):
    """不可变 Bot 版本快照（U2 运行时解析 / U3 管理面展示）"""

    id: str
    bot_id: str
    version_no: int
    status: str = "draft"
    config: Dict[str, Any] = Field(default_factory=dict)
    card_json: Dict[str, Any] = Field(default_factory=dict)
    rollout_percent: int = 0
    created_by: str = ""
    published_by: Optional[str] = None
    published_at: Optional[datetime] = None
    created_at: Optional[datetime] = None


class SessionBotMember(BaseModel):
    """会话 Bot 成员（U2 1v1；U4 群聊复用）"""

    id: str
    session_id: str
    bot_id: str
    bot_version_id: Optional[str] = None
    role: str = "member"
    status: str = "active"
    added_by: Optional[str] = None
    joined_at: Optional[datetime] = None


class LegacyBackfillReport(BaseModel):
    """legacy A2A -> Bot 回填报告"""
    scanned_a2a_servers: int = 0
    created_bots: int = 0
    created_versions: int = 0
    skipped_existing_bots: int = 0


class ShadowDiffItem(BaseModel):
    """单条影子差异"""

    a2a_server_id: Optional[str] = None
    bot_id: Optional[str] = None
    field: str
    expected: Any = None
    actual: Any = None


class ShadowDiffReport(BaseModel):
    """legacy 回填结果与现有 A2A 配置的等价性报告"""

    total_a2a_servers: int = 0
    total_legacy_bots: int = 0
    equivalent: bool = True
    diff_count: int = 0
    items: List[ShadowDiffItem] = Field(default_factory=list)
    missing_bot_a2a_server_ids: List[str] = Field(default_factory=list)
    orphan_bot_ids: List[str] = Field(default_factory=list)
