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

"""Bot 管理面服务（U3）

职责：
- Bot 身份创建/编辑/启停；
- 版本创建/编辑草稿/发布/切换 active（已发布版本不可变）；
- ACL 授权/撤销与授权查询；
- 全部写操作记结构化审计日志（`bot.audit`），操作者同时持久化到
  `created_by` / `published_by` / `bot_acl.created_by`。

权限语义（D5 治理收紧后）：
- `view`：可见性（目录/详情/版本列表）；
- `use`：可见 + 创建会话运行（消耗预算）；
- `manage`：可见 + 改配置/发版/授权，**不包含 `use`**；
- owner 与 ACL manage 拥有配置管理权；管理员不再隐式拥有他人 Bot
  的配置管理权，只能停用/归档（`can_admin_operate`）；
- 管理员对他人 Bot 仍可只读查看详情与版本列表（与目录 `view` 语义一致）。

开关语义：读接口随 `BOT_REGISTRY_MODE`（off=404）；写接口额外要求
`BOT_REGISTRY_MODE=on`（shadow/off 下写操作被拒绝）。
"""
import logging
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from app.application.errors.exceptions import (
    BadRequestError,
    ForbiddenError,
    NotFoundError,
)
from app.application.bots.registry.service import (
    can_admin_operate_bot,
    can_manage_bot,
    can_view_bot,
    is_admin,
)
from app.domain.bots.models.bot import (
    BotDescriptor,
    BotStatus,
    BotTransport,
    BotVersionSnapshot,
    BotVisibility,
)
from app.domain.bots.models.bot_runtime import parse_bot_runtime_config
from app.domain.identity.models.user import User
from app.domain.ports.storage.uow import IUnitOfWork

audit_logger = logging.getLogger("bot.audit")

_SLUG_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
_ACL_PERMISSIONS = ("view", "use", "manage")
_ACL_SUBJECT_TYPES = ("user", "role")
_ALLOWED_STATUS = (
    BotStatus.DRAFT.value,
    BotStatus.ACTIVE.value,
    BotStatus.DISABLED.value,
    BotStatus.ARCHIVED.value,
)


def _role_value(user: User) -> str:
    return user.role.value if hasattr(user.role, "value") else str(user.role)


def _utc_now() -> datetime:
    """数据库统一存 naive UTC 时间"""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _audit(
        actor: User,
        action: str,
        bot_id: Optional[str] = None,
        version_id: Optional[str] = None,
        subject: Optional[str] = None,
        **extra: Any,
) -> None:
    """结构化审计日志（固定前缀，便于采集与检索）"""
    audit_logger.info(
        "bot_audit actor=%s role=%s action=%s bot=%s version=%s subject=%s extra=%s",
        actor.id, _role_value(actor), action, bot_id or "-",
        version_id or "-", subject or "-", extra or {},
    )


class BotManagementService:
    """Bot 管理面写操作与授权管理"""

    def __init__(self, uow_factory) -> None:
        self._uow_factory = uow_factory

    # ==================== Bot 身份 ====================

    async def create_bot(
            self,
            user: User,
            *,
            slug: str,
            name: str,
            description: str = "",
            avatar_url: Optional[str] = None,
            visibility: str = BotVisibility.PRIVATE.value,
            capabilities: Optional[Dict[str, Any]] = None,
            metadata: Optional[Dict[str, Any]] = None,
            config: Optional[Dict[str, Any]] = None,
    ) -> BotDescriptor:
        """创建 Bot

        Args:
            user: 当前用户
            slug: 唯一标识
            name: 名称
            description: 描述
            avatar_url: 头像地址
            visibility: 可见性
            capabilities: 能力声明
            metadata: 扩展元数据
            config: 运行时配置
        """
        slug = (slug or "").strip()
        name = (name or "").strip()
        if not _SLUG_PATTERN.match(slug):
            raise BadRequestError("slug only supports lowercase letters, digits, hyphens and underscores, length 1-64")
        if not name:
            raise BadRequestError("Bot name cannot be empty")
        if visibility not in {item.value for item in BotVisibility}:
            raise BadRequestError(
                "visibility only supports private/team/public (team means role-based sharing, which requires a role grant in the ACL; it behaves like private when not configured)"
            )
        if visibility == BotVisibility.PUBLIC.value and not is_admin(user):
            raise ForbiddenError("Only platform administrators can create public Bots")
        runtime_config = self._validate_config(config)

        bot_id = str(uuid.uuid4())
        version_id = str(uuid.uuid4())
        async with self._uow_factory() as uow:
            if await uow.bot.get_by_slug(slug) is not None:
                raise BadRequestError("slug is already taken")
            await uow.bot.create_bot({
                "id": bot_id,
                "slug": slug,
                "name": name,
                "description": description or "",
                "avatar_url": avatar_url,
                "owner_user_id": user.id,
                "transport": BotTransport.LOCAL.value,
                "visibility": visibility,
                "status": BotStatus.DRAFT.value,
                "capabilities": capabilities or {},
                "metadata_": metadata or {},
            })
            await uow.bot.create_version({
                "id": version_id,
                "bot_id": bot_id,
                "version_no": 1,
                "status": "draft",
                "config": runtime_config,
                "card_json": {},
                "rollout_percent": 0,
                "created_by": user.id,
            })
            await uow.commit()
            bot = await uow.bot.get_any(bot_id)
        _audit(user, "bot.create", bot_id=bot_id, version_id=version_id)
        return self._decorate(bot, user, [])

    async def update_bot(
            self,
            user: User,
            bot_id: str,
            *,
            name: Optional[str] = None,
            description: Optional[str] = None,
            avatar_url: Optional[str] = None,
            visibility: Optional[str] = None,
            capabilities: Optional[Dict[str, Any]] = None,
            metadata: Optional[Dict[str, Any]] = None,
    ) -> BotDescriptor:
        """更新 Bot

        Args:
            user: 当前用户
            bot_id: Bot ID
            name: 名称
            description: 描述
            avatar_url: 头像地址
            visibility: 可见性
            capabilities: 能力声明
            metadata: 扩展元数据
        """
        if visibility is not None and visibility not in {
            item.value for item in BotVisibility
        }:
            raise BadRequestError(
                "visibility only supports private/team/public (team means role-based sharing, which requires a role grant in the ACL; it behaves like private when not configured)"
            )
        if visibility == BotVisibility.PUBLIC.value and not is_admin(user):
            raise ForbiddenError("Only platform administrators can make a Bot public")
        if name is not None and not name.strip():
            raise BadRequestError("Bot name cannot be empty")

        values: Dict[str, Any] = {}
        if name is not None:
            values["name"] = name.strip()
        if description is not None:
            values["description"] = description
        if avatar_url is not None:
            values["avatar_url"] = avatar_url
        if visibility is not None:
            values["visibility"] = visibility
        if capabilities is not None:
            values["capabilities"] = capabilities
        if metadata is not None:
            values["metadata_"] = metadata

        async with self._uow_factory() as uow:
            bot, grants = await self._load_manageable(uow, user, bot_id)
            if values:
                await uow.bot.update_bot(bot_id, values)
                await uow.commit()
                bot = await uow.bot.get_any(bot_id)
        _audit(user, "bot.update", bot_id=bot_id, fields=sorted(values))
        return self._decorate(bot, user, grants)

    async def set_status(
            self,
            user: User,
            bot_id: str,
            status: str,
    ) -> BotDescriptor:
        """设置 Bot 状态

        Args:
            user: 当前用户
            bot_id: Bot ID
            status: 目标状态
        """
        if status not in _ALLOWED_STATUS:
            raise BadRequestError("status only supports draft/active/disabled/archived")
        async with self._uow_factory() as uow:
            bot, grants = await self._load_operable(uow, user, bot_id)
            if status == BotStatus.ACTIVE.value:
                # 管理员治理动作仅含停用/归档，恢复启用由属主决定
                if not can_manage_bot(bot, user.id, _role_value(user), grants):
                    raise ForbiddenError("Administrators cannot enable other users' Bots, they can only disable or archive them")
                if not bot.active_version_id:
                    raise BadRequestError("Publish a version before enabling the Bot")
                version = await uow.bot.get_version(bot.active_version_id)
                if version is None or version.status != "published":
                    raise BadRequestError("The current active version is not published, so the Bot cannot be enabled")
            if status == BotStatus.ARCHIVED.value and bot.a2a_server_id:
                raise BadRequestError("A Bot bound to an A2A transport cannot be archived")
            await uow.bot.update_bot(bot_id, {"status": status})
            await uow.commit()
            bot = await uow.bot.get_any(bot_id)
        _audit(user, "bot.status", bot_id=bot_id, status=status)
        return self._decorate(bot, user, grants)

    # ==================== 版本 ====================

    async def list_versions(
            self,
            user: User,
            bot_id: str,
    ) -> List[BotVersionSnapshot]:
        """列出 Bot 版本

        Args:
            user: 当前用户
            bot_id: Bot ID
        """
        async with self._uow_factory() as uow:
            bot = await uow.bot.get_any(bot_id)
            if bot is None:
                raise NotFoundError("Bot not found")
            grants = await uow.bot.list_grants(bot_id)
            if not is_admin(user) and not can_view_bot(
                    bot, user.id, _role_value(user), grants,
            ):
                raise ForbiddenError(
                    "You cannot access this Bot: the owner needs to grant you view permission (role/team sharing or an individual grant); to transfer ownership, contact a super administrator"
                )
            return await uow.bot.list_versions(bot_id)

    async def create_version(
            self,
            user: User,
            bot_id: str,
            *,
            config: Optional[Dict[str, Any]] = None,
            card_json: Optional[Dict[str, Any]] = None,
    ) -> BotVersionSnapshot:
        """创建 Bot 版本

        Args:
            user: 当前用户
            bot_id: Bot ID
            config: 版本配置
            card_json: Agent Card
        """
        async with self._uow_factory() as uow:
            bot, _grants = await self._load_manageable(uow, user, bot_id)
            if not config or not card_json:
                base = await self._resolve_inherit_version(uow, bot)
                if base is not None:
                    config = config or base.config
                    card_json = card_json or base.card_json
            runtime_config = self._validate_config(config)
            version = await uow.bot.create_version_locked(bot_id, {
                "id": str(uuid.uuid4()),
                "status": "draft",
                "config": runtime_config,
                "card_json": card_json or {},
                "rollout_percent": 0,
                "created_by": user.id,
            })
            await uow.commit()
        if version is None:
            raise NotFoundError("Bot not found")
        _audit(
            user, "version.create", bot_id=bot_id,
            version_id=version.id, version_no=version.version_no,
        )
        return version

    async def update_version(
            self,
            user: User,
            bot_id: str,
            version_id: str,
            *,
            config: Dict[str, Any],
            card_json: Optional[Dict[str, Any]] = None,
    ) -> BotVersionSnapshot:
        """更新 Bot 版本

        Args:
            user: 当前用户
            bot_id: Bot ID
            version_id: 版本 ID
            config: 版本配置
            card_json: Agent Card
        """
        runtime_config = self._validate_config(config)
        async with self._uow_factory() as uow:
            await self._load_manageable(uow, user, bot_id)
            version = await self._load_version(uow, bot_id, version_id)
            if version.status != "draft":
                raise BadRequestError(
                    "A published version cannot be modified, please create a new version first"
                )
            await uow.bot.update_version_config(
                version_id, runtime_config, card_json,
            )
            await uow.commit()
            updated = await uow.bot.get_version(version_id)
        _audit(user, "version.update", bot_id=bot_id, version_id=version_id)
        return updated

    async def publish_version(
            self,
            user: User,
            bot_id: str,
            version_id: str,
    ) -> BotVersionSnapshot:
        """发布 Bot 版本

        Args:
            user: 当前用户
            bot_id: Bot ID
            version_id: 版本 ID
        """
        async with self._uow_factory() as uow:
            bot, _grants = await self._load_manageable(uow, user, bot_id)
            if bot.status is BotStatus.ARCHIVED:
                raise BadRequestError("Archived Bots cannot publish versions")
            if bot.visibility is BotVisibility.PUBLIC:
                if not is_admin(user):
                    raise ForbiddenError("Publishing a public Bot requires platform administrator review")
                # 管理员发布他人 Bot 的新版本属于修改，仅允许发布自己拥有的 Bot
                if bot.owner_user_id != user.id:
                    raise ForbiddenError("Administrators cannot modify other users' Bot configuration, they can only disable or archive it")
            version = await self._load_version(uow, bot_id, version_id)
            if version.status != "draft":
                raise BadRequestError("This version is already published, no need to publish again")
            self._validate_config(version.config)
            await uow.bot.publish_version(version_id, user.id, _utc_now())
            await uow.bot.set_active_version(bot_id, version_id)
            if bot.status is BotStatus.DRAFT:
                await uow.bot.update_bot(
                    bot_id, {"status": BotStatus.ACTIVE.value},
                )
            await uow.commit()
            published = await uow.bot.get_version(version_id)
        _audit(user, "version.publish", bot_id=bot_id, version_id=version_id)
        return published

    async def switch_active_version(
            self,
            user: User,
            bot_id: str,
            version_id: str,
    ) -> BotDescriptor:
        """切换 Bot 生效版本

        Args:
            user: 当前用户
            bot_id: Bot ID
            version_id: 版本 ID
        """
        async with self._uow_factory() as uow:
            _bot, grants = await self._load_manageable(uow, user, bot_id)
            version = await self._load_version(uow, bot_id, version_id)
            if version.status != "published":
                raise BadRequestError("Only published versions can be activated")
            await uow.bot.set_active_version(bot_id, version_id)
            await uow.commit()
            bot = await uow.bot.get_any(bot_id)
        _audit(
            user, "version.switch_active",
            bot_id=bot_id, version_id=version_id,
        )
        return self._decorate(bot, user, grants)

    # ==================== ACL ====================

    async def list_grants(self, user: User, bot_id: str) -> List[Dict[str, str]]:
        """列出 Bot 授权

        Args:
            user: 当前用户
            bot_id: Bot ID
        """
        async with self._uow_factory() as uow:
            await self._load_manageable(uow, user, bot_id)
            grants = await uow.bot.list_grants(bot_id)
        return [
            {
                "subject_type": grant.subject_type,
                "subject_id": grant.subject_id,
                "permission": grant.permission,
            }
            for grant in grants
        ]

    async def grant(
            self,
            user: User,
            bot_id: str,
            *,
            subject_type: str,
            subject_id: str,
            permission: str,
    ) -> bool:
        """授予 Bot 使用权限

        Args:
            user: 当前用户
            bot_id: Bot ID
            subject_type: 授权对象类型
            subject_id: 授权对象 ID
            permission: 权限类型
        """
        self._validate_grant(subject_type, subject_id, permission)
        async with self._uow_factory() as uow:
            await self._load_manageable(uow, user, bot_id)
            created = await uow.bot.add_grant({
                "bot_id": bot_id,
                "subject_type": subject_type,
                "subject_id": subject_id,
                "permission": permission,
                "created_by": user.id,
            })
            await uow.commit()
        _audit(
            user, "acl.grant", bot_id=bot_id,
            subject=f"{subject_type}:{subject_id}:{permission}",
            created=created,
        )
        return created

    async def revoke(
            self,
            user: User,
            bot_id: str,
            *,
            subject_type: str,
            subject_id: str,
            permission: str,
    ) -> None:
        """回收 Bot 使用权限

        Args:
            user: 当前用户
            bot_id: Bot ID
            subject_type: 授权对象类型
            subject_id: 授权对象 ID
            permission: 权限类型
        """
        self._validate_grant(subject_type, subject_id, permission)
        async with self._uow_factory() as uow:
            await self._load_manageable(uow, user, bot_id)
            removed = await uow.bot.delete_grant(
                bot_id, subject_type, subject_id, permission,
            )
            if not removed:
                raise NotFoundError("Authorization record not found")
            await uow.commit()
        _audit(
            user, "acl.revoke", bot_id=bot_id,
            subject=f"{subject_type}:{subject_id}:{permission}",
        )

    # ==================== 内部 ====================

    @staticmethod
    async def _resolve_inherit_version(
            uow: IUnitOfWork,
            bot: BotDescriptor,
    ) -> Optional[BotVersionSnapshot]:
        """新建草稿的继承基线：激活版本 > 最新已发布版本 > 最新版本"""
        if bot.active_version_id:
            active = await uow.bot.get_version(bot.active_version_id)
            if active is not None:
                return active
        versions = await uow.bot.list_versions(bot.id)
        for version in versions:
            if version.status == "published":
                return version
        return versions[0] if versions else None

    @staticmethod
    def _validate_config(config: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        """校验版本配置，返回归一化后的字典"""
        try:
            parsed = parse_bot_runtime_config(config or {})
        except ValueError as exc:
            raise BadRequestError(str(exc)) from exc
        return parsed.model_dump(mode="json")

    @staticmethod
    def _validate_grant(
            subject_type: str,
            subject_id: str,
            permission: str,
    ) -> None:
        if subject_type not in _ACL_SUBJECT_TYPES:
            raise BadRequestError("subject_type only supports user/role")
        if not (subject_id or "").strip():
            raise BadRequestError("subject_id cannot be empty")
        if permission not in _ACL_PERMISSIONS:
            raise BadRequestError("permission only supports view/use/manage")

    @staticmethod
    async def _load_version(
            uow: IUnitOfWork,
            bot_id: str,
            version_id: str,
    ) -> BotVersionSnapshot:
        version = await uow.bot.get_version(version_id)
        if version is None or version.bot_id != bot_id:
            raise NotFoundError("Bot version not found")
        return version

    @staticmethod
    async def _load_bot_and_grants(
            uow: IUnitOfWork,
            bot_id: str,
    ) -> Tuple[BotDescriptor, List[Any]]:
        bot = await uow.bot.get_any(bot_id)
        if bot is None:
            raise NotFoundError("Bot not found")
        grants = await uow.bot.list_grants(bot_id)
        return bot, grants

    async def _load_manageable(
            self,
            uow: IUnitOfWork,
            user: User,
            bot_id: str,
    ) -> Tuple[BotDescriptor, List[Any]]:
        """配置管理校验：owner 或 ACL manage；管理员对他人 Bot 显式拒绝"""
        bot, grants = await self._load_bot_and_grants(uow, bot_id)
        if not can_manage_bot(
                bot, user.id, _role_value(user), grants,
        ):
            if is_admin(user):
                raise ForbiddenError(
                    "Administrators cannot modify other users' Bot configuration, they can only disable or archive it",
                )
            raise ForbiddenError(
                "You cannot manage this Bot: only the owner or members with manage authorization can; for configuration, contact the owner for authorization or contact a super administrator to transfer ownership",
            )
        return bot, grants

    async def _load_operable(
            self,
            uow: IUnitOfWork,
            user: User,
            bot_id: str,
    ) -> Tuple[BotDescriptor, List[Any]]:
        """治理动作校验：owner / ACL manage / 管理员（停用、归档）"""
        bot, grants = await self._load_bot_and_grants(uow, bot_id)
        if not (
                can_manage_bot(bot, user.id, _role_value(user), grants)
                or can_admin_operate_bot(bot, user)
        ):
            raise ForbiddenError(
                "You cannot manage this Bot: only the owner, members with manage authorization or administrators can; contact the owner for authorization or contact a super administrator",
            )
        return bot, grants

    @staticmethod
    def _decorate(
            bot: BotDescriptor,
            user: User,
            grants: Optional[List[Any]] = None,
    ) -> BotDescriptor:
        """补充管理/治理权限标记，供前端按能力而非角色渲染入口"""
        return bot.model_copy(update={
            "can_manage": can_manage_bot(
                bot, user.id, _role_value(user), grants,
            ),
            "can_admin_operate": can_admin_operate_bot(bot, user),
        })
