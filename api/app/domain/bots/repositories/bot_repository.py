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

"""Bot 注册表仓库协议（U1 只读目录 + legacy 回填；U2 会话绑定）"""
from typing import Any, Dict, List, Optional, Protocol, Tuple

from app.domain.bots.models.bot import (
    BotAclGrant,
    BotDescriptor,
    BotVersionSnapshot,
    SessionBotMember,
)


class BotRepository(Protocol):
    """Bot 注册表仓库协议"""

    async def list_visible(
            self,
            user_id: str,
            role: str,
            scope: str = "usable",
            include_archived: bool = False,
    ) -> List[BotDescriptor]:
        """列出可见的Bot

        Args:
            user_id: 用户 ID
            role: 参数
            scope: 作用域
            include_archived: 参数
        """
        ...

    async def get_any(self, bot_id: str) -> Optional[BotDescriptor]:
        """读取任意归属的Bot

        Args:
            bot_id: Bot ID
        """
        ...

    async def list_grants(self, bot_id: str) -> List[BotAclGrant]:
        """列出授权记录

        Args:
            bot_id: Bot ID
        """
        ...

    async def list_grants_for_bots(
            self, bot_ids: List[str],
    ) -> Dict[str, List[BotAclGrant]]:
        """列出 Bot 授权记录

        Args:
            bot_ids: 参数
        """
        ...

    async def list_bound_bots(self) -> List[BotDescriptor]:
        """读取所有绑定 a2a_server 的 Bot（影子 diff 用）"""
        ...

    async def impact_by_owner(self, owner_user_id: str) -> Dict[str, int]:
        """统计归属方的资产影响面

        Args:
            owner_user_id: 归属用户 ID
        """
        ...

    async def archive_and_transfer_by_owner(
            self, owner_user_id: str, new_owner_user_id: str,
    ) -> int:
        """按归属归档并转移资产

        Args:
            owner_user_id: 归属用户 ID
            new_owner_user_id: 参数
        """
        ...

    async def count_by_owner_grouped(self) -> List[Tuple[str, str, int]]:
        """按归属分组统计数量
        """
        ...

    async def count_orphan_owner(self) -> int:
        """统计无归属记录数
        """
        ...

    async def list_orphan_owner_sample(
            self, limit: int = 20,
    ) -> List[Tuple[str, str, Optional[str]]]:
        """抽样列出无归属资产

        Args:
            limit: 返回数量上限
        """
        ...

    async def insert_legacy_bot(self, values: Dict[str, Any]) -> bool:
        """写入存量 Bot 记录

        Args:
            values: 字段键值对
        """
        ...

    async def insert_legacy_version(self, values: Dict[str, Any]) -> bool:
        """写入存量 Bot 版本记录

        Args:
            values: 字段键值对
        """
        ...

    async def get_version(self, version_id: str) -> Optional[BotVersionSnapshot]:
        """查询版本

        Args:
            version_id: 版本 ID
        """
        ...

    async def create_bot(self, values: Dict[str, Any]) -> None:
        """创建 Bot

        Args:
            values: 字段键值对
        """
        ...

    async def create_version(self, values: Dict[str, Any]) -> None:
        """创建版本

        Args:
            values: 字段键值对
        """
        ...

    async def set_active_version(self, bot_id: str, version_id: str) -> None:
        """设置当前生效版本

        Args:
            bot_id: Bot ID
            version_id: 版本 ID
        """
        ...

    async def add_session_member(
            self,
            session_id: str,
            bot_id: str,
            bot_version_id: Optional[str],
            role: str = "member",
            added_by: Optional[str] = None,
    ) -> bool:
        """添加会话成员

        Args:
            session_id: 会话 ID
            bot_id: Bot ID
            bot_version_id: 参数
            role: 参数
            added_by: 参数
        """
        ...

    async def list_session_members(self, session_id: str) -> List[SessionBotMember]:
        """列出会话成员

        Args:
            session_id: 会话 ID
        """
        ...

    async def remove_session_member(self, session_id: str, bot_id: str) -> bool:
        """移除会话成员

        Args:
            session_id: 会话 ID
            bot_id: Bot ID
        """
        ...

    # ==================== U3 管理面写操作 ====================

    async def get_by_slug(self, slug: str) -> Optional[BotDescriptor]:
        """按 slug 查询Bot

        Args:
            slug: 唯一标识 slug
        """
        ...

    async def update_bot(self, bot_id: str, values: Dict[str, Any]) -> bool:
        """更新 Bot

        Args:
            bot_id: Bot ID
            values: 字段键值对
        """
        ...

    async def list_versions(self, bot_id: str) -> List[BotVersionSnapshot]:
        """列出版本

        Args:
            bot_id: Bot ID
        """
        ...

    async def create_version_locked(
            self,
            bot_id: str,
            values: Dict[str, Any],
    ) -> Optional[BotVersionSnapshot]:
        """在锁内创建版本

        Args:
            bot_id: Bot ID
            values: 字段键值对
        """
        ...

    async def update_version_config(
            self,
            version_id: str,
            config: Dict[str, Any],
            card_json: Optional[Dict[str, Any]] = None,
    ) -> bool:
        """更新版本配置

        Args:
            version_id: 版本 ID
            config: 参数
            card_json: 参数
        """
        ...

    async def publish_version(
            self,
            version_id: str,
            publisher: str,
            published_at,
    ) -> bool:
        """发布版本

        Args:
            version_id: 版本 ID
            publisher: 参数
            published_at: 参数
        """
        ...

    async def add_grant(self, values: Dict[str, Any]) -> bool:
        """新增授权记录

        Args:
            values: 字段键值对
        """
        ...

    async def delete_grant(
            self,
            bot_id: str,
            subject_type: str,
            subject_id: str,
            permission: str,
    ) -> bool:
        """删除授权记录

        Args:
            bot_id: Bot ID
            subject_type: 参数
            subject_id: 参数
            permission: 参数
        """
        ...
