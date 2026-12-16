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

"""Bot 注册表只读目录服务（U1）

职责：
- 可见性：public / owner / ACL 显式授权；team 暂由 ACL 表达；
- 详情：不可见返回 403，不存在返回 404；
- 影子 diff：对比 legacy 回填结果与现有 A2A 配置，输出结构化差异。
"""
from typing import Dict, List, Optional

from app.application.errors.exceptions import ForbiddenError, NotFoundError
from app.domain.bots.models.bot import (
    BotAclGrant,
    BotDescriptor,
    BotVisibility,
    ShadowDiffItem,
    ShadowDiffReport,
)
from app.domain.app_config.models.app_config import A2AServerConfig
from app.domain.identity.models.user import User, UserRole
from app.domain.bots.compat.legacy_mapping import (
    legacy_name,
    legacy_slug,
    legacy_status,
    legacy_version_id,
    legacy_visibility,
)


def is_admin(user: User) -> bool:
    """判断用户是否为管理员

    Args:
        user: 当前用户

    Returns:
        bool: 管理员返回 True
    """
    return user.role in (UserRole.SUPER_ADMIN, UserRole.ADMIN)


def _grant_applies(bot: BotDescriptor, grant: BotAclGrant) -> bool:
    """D7: role 授权只在 team/public 生效

    `private` 只认显式用户授权；`team` 通过 role 授权表达"按角色共享"。
    """
    if grant.subject_type == "role" and bot.visibility is BotVisibility.PRIVATE:
        return False
    return True


def can_view_bot(
        bot: BotDescriptor,
        user_id: str,
        role: str,
        grants: Optional[List[BotAclGrant]] = None,
) -> bool:
    """判断用户是否可查看 Bot

    Args:
        bot: Bot 记录
        user_id: 用户 ID
        role: 用户角色
        grants: 授权记录

    Returns:
        bool: 可查看返回 True
    """
    if bot.owner_user_id == user_id:
        return True
    if bot.visibility is BotVisibility.PUBLIC:
        return True
    return any(
        grant.permission in ("view", "use", "manage")
        and _grant_applies(bot, grant)
        and grant.matches(user_id, role)
        for grant in (grants or [])
    )


def can_use_bot(
        bot: BotDescriptor,
        user_id: str,
        role: str,
        grants: Optional[List[BotAclGrant]] = None,
        is_admin: bool = False,
) -> bool:
    """判断用户是否可使用 Bot

    Args:
        bot: Bot 记录
        user_id: 用户 ID
        role: 用户角色
        grants: 授权记录
        is_admin: 是否管理员

    Returns:
        bool: 可使用返回 True
    """
    if is_admin:
        return True
    if bot.owner_user_id and bot.owner_user_id == user_id:
        return True
    if bot.visibility is BotVisibility.PUBLIC:
        return True
    return any(
        grant.permission == "use"
        and _grant_applies(bot, grant)
        and grant.matches(user_id, role)
        for grant in (grants or [])
    )


def can_manage_bot(
        bot: BotDescriptor,
        user_id: str,
        role: str,
        grants: Optional[List[BotAclGrant]] = None,
) -> bool:
    """判断用户是否可管理 Bot

    Args:
        bot: Bot 记录
        user_id: 用户 ID
        role: 用户角色
        grants: 授权记录

    Returns:
        bool: 可管理返回 True
    """
    if bot.owner_user_id and bot.owner_user_id == user_id:
        return True
    return any(
        grant.permission == "manage" and grant.matches(user_id, role)
        for grant in (grants or [])
    )


def can_admin_operate_bot(bot: BotDescriptor, user: User) -> bool:
    """判断管理员是否可操作 Bot

    Args:
        bot: Bot 记录
        user: 当前用户

    Returns:
        bool: 可操作返回 True
    """
    del bot  # 治理动作只取决于操作者角色，保留参数以表达调用语义
    return is_admin(user)


def build_shadow_diff(
        servers: List[A2AServerConfig],
        bots: List[BotDescriptor],
) -> ShadowDiffReport:
    """构建 A2A 服务与 Bot 的差异视图

    Args:
        servers: A2A 服务列表
        bots: Bot 列表

    Returns:
        dict: 差异结果
    """
    report = ShadowDiffReport(total_a2a_servers=len(servers))
    bots_by_server = {
        bot.a2a_server_id: bot for bot in bots if bot.a2a_server_id
    }
    report.total_legacy_bots = len(bots_by_server)
    server_ids = {server.id for server in servers}

    for server in servers:
        bot = bots_by_server.get(server.id)
        if bot is None:
            report.missing_bot_a2a_server_ids.append(server.id)
            report.items.append(ShadowDiffItem(
                a2a_server_id=server.id,
                field="bot",
                expected="present",
                actual="missing",
            ))
            continue

        expected_values = {
            "name": legacy_name(server),
            "slug": legacy_slug(server.id),
            "visibility": legacy_visibility(server),
            "status": legacy_status(server),
            "owner_user_id": server.owner_user_id,
            "active_version_id": legacy_version_id(server.id),
        }
        for field, expected in expected_values.items():
            actual = getattr(bot, field)
            if actual != expected:
                report.items.append(ShadowDiffItem(
                    a2a_server_id=server.id,
                    bot_id=bot.id,
                    field=field,
                    expected=expected,
                    actual=actual,
                ))

    report.orphan_bot_ids = sorted(
        bot.id for server_id, bot in bots_by_server.items()
        if server_id not in server_ids
    )
    report.diff_count = len(report.items) + len(report.orphan_bot_ids)
    report.equivalent = report.diff_count == 0
    return report


class BotRegistryService:
    """Bot 目录读取与影子校验"""

    def __init__(self, uow_factory) -> None:
        self._uow_factory = uow_factory

    async def list_bots(
            self,
            user: User,
            scope: str = "usable",
            include_archived: bool = False,
    ) -> List[BotDescriptor]:
        """列出可见 Bot

        Args:
            user: 当前用户
            scope: 查询范围
            include_archived: 是否包含归档

        Returns:
            list: Bot 列表
        """
        if scope == "all" and not is_admin(user):
            raise ForbiddenError("Only administrators can view all Bots")
        async with self._uow_factory() as uow:
            bots = await uow.bot.list_visible(
                user_id=user.id,
                role=user.role.value if hasattr(user.role, "value") else str(user.role),
                scope=scope,
                include_archived=include_archived,
            )
            grants_by_bot = await uow.bot.list_grants_for_bots([bot.id for bot in bots])
            owners = await self._load_owners(uow, bots)
        return [
            self._decorate(
                bot, user, grants_by_bot.get(bot.id, []),
                owners.get(bot.owner_user_id or ""),
            )
            for bot in bots
        ]

    async def get_bot(self, user: User, bot_id: str) -> BotDescriptor:
        """读取指定 Bot

        Args:
            user: 当前用户
            bot_id: Bot ID
        """
        async with self._uow_factory() as uow:
            bot = await uow.bot.get_any(bot_id)
            if bot is None:
                raise NotFoundError("Bot not found")
            grants = await uow.bot.list_grants(bot_id)
            owner = (
                await uow.user.get_by_id(bot.owner_user_id)
                if bot.owner_user_id else None
            )
        if not is_admin(user) and not can_view_bot(
                bot, user.id, _role_value(user), grants,
        ):
            raise ForbiddenError(
                "You cannot access this Bot: the owner needs to grant you view permission (role/team sharing or an individual grant); to transfer ownership, contact a super administrator"
            )
        return self._decorate(bot, user, grants, owner)

    async def shadow_diff(self) -> ShadowDiffReport:
        """生成 legacy 回填等价性报告"""
        async with self._uow_factory() as uow:
            servers = await uow.a2a_server.get_all()
            bots = await uow.bot.list_bound_bots()
        return build_shadow_diff(servers, bots)

    @staticmethod
    async def _load_owners(uow, bots: List[BotDescriptor]) -> Dict[str, User]:
        """按去重后的归属用户 ID 加载属主，供目录展示归属人

        Args:
            uow: 工作单元
            bots: 当前批次 Bot

        Returns:
            dict: 用户 ID 到用户对象的映射；已删除的属主不出现
        """
        owners: Dict[str, User] = {}
        for owner_id in {bot.owner_user_id for bot in bots if bot.owner_user_id}:
            owner = await uow.user.get_by_id(owner_id)
            if owner is not None:
                owners[owner_id] = owner
        return owners

    @staticmethod
    def _decorate(
            bot: BotDescriptor,
            user: User,
            grants: Optional[List[BotAclGrant]] = None,
            owner: Optional[User] = None,
    ) -> BotDescriptor:
        """补充当前用户的管理/治理权限标记与属主展示字段

        - can_manage：owner 或 ACL manage（管理员不再隐式拥有）；
        - can_admin_operate：仅管理员，用于停用/归档等治理动作。
        """
        return bot.model_copy(update={
            "can_manage": can_manage_bot(
                bot, user.id, _role_value(user), grants,
            ),
            "can_admin_operate": can_admin_operate_bot(bot, user),
            "owner_username": owner.username if owner else None,
            "owner_display_name": owner.display_name if owner else None,
        })


def _role_value(user: User) -> str:
    """兼容枚举与字符串两种角色表示"""
    return user.role.value if hasattr(user.role, "value") else str(user.role)
