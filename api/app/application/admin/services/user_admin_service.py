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

"""用户管理子服务：列表、角色/状态/资料/密码、删除、会话列表。"""
import json
from app.application.admin.models import AdminUserItem, PaginationMeta
from app.application.errors.exceptions import (
    AssetDeletionBlockedError,
    BadRequestError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
)
from app.core.config import get_settings
from app.core.security import hash_password
from app.domain.identity.models.user import User, UserRole
from app.domain.identity.models.user_contact import UserContact
from app.domain.ports.storage.session_prompt_cache import ISessionPromptCache
from app.domain.ports.storage.uow import IUnitOfWork
from app.domain.sessions.models.session import Session
from datetime import datetime, timezone
from sqlalchemy.exc import IntegrityError
from typing import Callable, Dict, List, Optional, Tuple
from app.application.admin.base import AdminSubService, logger
from app.application.admin.services.asset_admin_service import AssetAdminService
from app.core.i18n import localized
from app.core.features import is_subscription_plan_enabled
from app.core.i18n import localized
from app.domain.subscription.models.plan import SubscriptionSubjectType


class UserAdminService(AdminSubService):
    """用户管理子服务：列表、角色/状态/资料/密码、删除、会话列表。"""

    def __init__(
            self,
            uow_factory: Callable[[], IUnitOfWork],
            asset_service: AssetAdminService,
            prompt_cache: Optional[ISessionPromptCache] = None,
    ) -> None:
        """初始化用户子服务并注入资产处置子服务"""
        super().__init__(uow_factory, prompt_cache)
        self._assets = asset_service

    # ==================== 用户管理 ====================

    async def create_user(
        self,
        username: str,
        password: str,
        phone: str = "",
        email: str = "",
        role: str = UserRole.USER.value,
    ) -> AdminUserItem:
        """Create a user with a hashed password and a non-privileged default role."""
        if role not in (UserRole.USER.value, UserRole.ADMIN.value):
            raise BadRequestError("Only user and admin roles can be assigned")
        normalized_username = username.strip()
        normalized_email = email.strip().casefold()
        if not normalized_username:
            raise BadRequestError("A username is required")
        if not phone.strip() and not normalized_email:
            raise BadRequestError("A phone number or email address is required")

        async with self._uow_factory() as uow:
            if await uow.user.get_by_username(normalized_username):
                raise BadRequestError("Unable to create user with the supplied details")
            if phone.strip() and await uow.user.get_by_phone(phone.strip()):
                raise BadRequestError("Unable to create user with the supplied details")
            if normalized_email and await uow.user.get_by_email(normalized_email):
                raise BadRequestError("Unable to create user with the supplied details")
            if normalized_email and await uow.user_contact.get_by_value("email", normalized_email):
                raise BadRequestError("Unable to create user with the supplied details")
            user = User(
                username=normalized_username,
                phone=phone.strip(),
                email=normalized_email or None,
                hashed_password=hash_password(password),
                role=UserRole(role),
                is_active=True,
            )
            try:
                await uow.user.save(user)
            except ConflictError:
                raise BadRequestError("Unable to create user with the supplied details") from None
            if normalized_email:
                # 管理员创建的邮箱视为已验证，允许后续使用邮箱+密码登录
                await uow.user_contact.save(UserContact(
                    user_id=user.id,
                    channel="email",
                    normalized_value=normalized_email,
                    verified_at=datetime.now(timezone.utc),
                ))
            role_names = await self._platform_role_names(uow)
        return self._user_to_item(user, role_names)

    async def list_users(
        self, page: int = 1, page_size: int = 20,
        mcp_server: Optional[str] = None,
        a2a_server: Optional[str] = None,
        role: Optional[str] = None,
        search: Optional[str] = None,
    ) -> Tuple[List[AdminUserItem], PaginationMeta]:
        """获取用户列表(分页,含MCP/A2A权限摘要)

        可选筛选条件:
        - mcp_server/a2a_server: 按已授权服务筛选
        - role: 按角色筛选
        - search: 按用户名/手机号/显示名模糊搜索

        Args:
            page: 页码
            page_size: 每页数量
            mcp_server: MCP 服务端名称
            a2a_server: A2A 服务端名称
            role: 角色
            search: 搜索
        """
        page = max(1, page)
        page_size = max(1, min(page_size, 100))
        offset = (page - 1) * page_size

        async with self._uow_factory() as uow:
            users, total = await uow.user.get_all_paginated(
                offset, page_size, mcp_server, a2a_server, role, search,
            )
            user_ids = [u.id for u in users]
            mcp_perms = await uow.permission.get_bulk_mcp_permissions(user_ids)
            a2a_perms = await uow.permission.get_bulk_a2a_permissions(user_ids)
            # 组织与计划为增量字段
            org_counts: Dict[str, int] = await uow.organization.count_members_by_user_ids(user_ids)
            plan_keys: Dict[str, str] = {}
            plan_names: Dict[str, Optional[str]] = {}
            if is_subscription_plan_enabled():
                plan_keys = await uow.subscription.list_active_plan_keys(
                    SubscriptionSubjectType.USER.value, user_ids,
                )
                if plan_keys:
                    plan_name_map = {
                        plan.key: plan.name
                        for plan in await uow.subscription.list_plans()
                    }
                    plan_names = {
                        user_id: plan_name_map.get(plan_key)
                        for user_id, plan_key in plan_keys.items()
                    }
            # 角色显示名来自角色表（平台角色可改名），users.role 仍是唯一判定值
            role_names = await self._platform_role_names(uow)

        items = []
        for u in users:
            item = self._user_to_item(u, role_names)
            item.mcp_count = len(mcp_perms.get(u.id, []))
            item.a2a_count = len(a2a_perms.get(u.id, []))
            item.org_count = org_counts.get(u.id, 0)
            item.plan_key = plan_keys.get(u.id)
            item.plan_name = plan_names.get(u.id)
            items.append(item)

        total_pages = (total + page_size - 1) // page_size if page_size > 0 else 0
        pagination = PaginationMeta(
            page=page, page_size=page_size, total=total, total_pages=total_pages,
        )
        return items, pagination

    async def update_user_role(
        self, user_id: str, role: str,
    ) -> AdminUserItem:
        """更新用户角色(超管不可被修改)

        Args:
            user_id: 用户 ID
            role: 角色
        """
        if role not in (UserRole.ADMIN.value, UserRole.USER.value):
            raise BadRequestError(localized("Invalid role: {role}, only admin/user are supported", role=role))

        async with self._uow_factory() as uow:
            user = await uow.user.get_by_id(user_id)
            if not user:
                raise NotFoundError(localized("User [{user_id}] not found", user_id=user_id))
            self._check_super_admin_protection(user)
            user.role = UserRole(role)
            await uow.user.save(user)
            await uow.user.bump_authz_version([user.id])
            role_names = await self._platform_role_names(uow)

        return self._user_to_item(user, role_names)

    async def update_user_status(
        self, user_id: str, is_active: bool, operator_id: Optional[str] = None,
    ) -> AdminUserItem:
        """启用/禁用用户(超管不可被禁用,管理员不可禁用自己)

        :param operator_id: 发起操作的管理员ID,用于禁止禁用自己

        Args:
            user_id: 用户 ID
            is_active: 是否启用
            operator_id: 操作者 ID
        """
        if not is_active and operator_id and operator_id == user_id:
            raise BadRequestError("You cannot disable your own account")

        async with self._uow_factory() as uow:
            user = await uow.user.get_by_id(user_id)
            if not user:
                raise NotFoundError(localized("User [{user_id}] not found", user_id=user_id))
            self._check_super_admin_protection(user)
            user.is_active = is_active
            await uow.user.save(user)

        return self._user_to_item(user)

    async def update_user_profile(
        self, user_id: str,
        display_name: Optional[str] = None,
        phone: Optional[str] = None,
        email: Optional[str] = None,
        avatar: Optional[str] = None,
    ) -> AdminUserItem:
        """更新用户基本信息(仅非空字段,支持部分更新)

        可编辑字段: display_name/phone/email/avatar。
        与角色/状态/删除不同,基本信息编辑不触发超管保护:
        这些字段为展示性信息,不涉及权限或安全敏感操作。
        username 不在此范围(涉及SSO主键,不可变更)。

        Args:
            user_id: 用户 ID
            display_name: 显示名称
            phone: 手机号
            email: 邮箱
            avatar: 头像
        """
        async with self._uow_factory() as uow:
            user = await uow.user.get_by_id(user_id)
            if not user:
                raise NotFoundError(localized("User [{user_id}] not found", user_id=user_id))

            if display_name is not None:
                user.display_name = display_name
            if phone is not None:
                user.phone = phone
            if email is not None:
                normalized_email = email.strip().casefold()
                if normalized_email:
                    owner = await uow.user_contact.get_by_value("email", normalized_email)
                    if owner and owner.user_id != user.id:
                        raise BadRequestError("Unable to update user with the supplied details")
                    existing = await uow.user.get_by_email(normalized_email)
                    if existing and existing.id != user.id:
                        raise BadRequestError("Unable to update user with the supplied details")
                # 管理员维护的邮箱同步重建已验证联系方式，保证邮箱+密码登录可用
                await uow.user_contact.delete_by_user_and_channel(user.id, "email")
                if normalized_email:
                    await uow.user_contact.save(UserContact(
                        user_id=user.id,
                        channel="email",
                        normalized_value=normalized_email,
                        verified_at=datetime.now(timezone.utc),
                    ))
                user.email = normalized_email or None
            if avatar is not None:
                user.avatar = avatar

            user.updated_at = datetime.now()
            await uow.user.save(user)

        return self._user_to_item(user)

    async def set_user_password(self, user_id: str, password: str) -> None:
        """设置/重置用户登录密码(手机号+密码登录)

        需 `admin.users.write`；超管账户受保护，密码以 PBKDF2 哈希存储，明文不落库。

        Args:
            user_id: 用户 ID
            password: 密码
        """
        async with self._uow_factory() as uow:
            user = await uow.user.get_by_id(user_id)
            if not user:
                raise NotFoundError(localized("User [{user_id}] not found", user_id=user_id))
            self._check_super_admin_protection(user)
            user.hashed_password = hash_password(password)
            user.updated_at = datetime.now()
            await uow.user.save(user)

    async def delete_user(
            self, user_id: str,
            confirm_user_id: Optional[str] = None,
            archive_assets: bool = False,
            revoke_inbound: bool = False,
            force_public: bool = False,
            operator_id: Optional[str] = None,
            locale: Optional[str] = None,
    ) -> Dict[str, int]:
        """删除用户(资产影响预检 + 资源级处置)

        规则:
        - 无资产: 保持原语义直接删除;
        - 有资产: 必须 confirm_user_id == user_id 显式确认;
        - archive_assets=true: 资源级处置(见 dispose_owned_assets), 私有Bot/
          自建MCP/A2A/个人技能不再因属主外键(RESTRICT)阻断删号;
        - 未开启 archive_assets 时按资产类型精确阻断, 并给出对应放行位,
          避免把"删不掉"笼统归因为外键。

        处置顺序先代码后外键: 先吊销凭证、再改属/归档, 最后删用户行;
        不通过放宽外键约束绕过。

        返回各处置项条数, 供审计与前端结果呈现。

        Args:
            user_id: 用户 ID
            confirm_user_id: 确认用户 ID
            archive_assets: 归档资产
            revoke_inbound: 吊销入站
            force_public: 是否强制公开
            operator_id: 操作者 ID
            locale: 请求语言（资产影响面与阻断文案按此渲染）
        """
        async with self._uow_factory() as uow:
            # 行锁串行化并发删号: 后到的事务在锁释放后读到用户已不存在, 返回404
            user = await uow.user.get_by_id_for_update(user_id)
            if not user:
                raise NotFoundError(localized("User [{user_id}] not found", user_id=user_id))
            self._check_super_admin_protection(user)
            impact = await self._assets.collect_asset_impact(uow, user_id, locale)
            if self._assets.has_assets(impact):
                if confirm_user_id != user_id:
                    raise AssetDeletionBlockedError(
                        msg="The user has related assets, so the deletion was blocked; review the impact and explicitly pass confirm_user_id",
                        impact=impact,
                        remediation=self._assets.delete_block_remediation(locale),
                    )
                if not archive_assets:
                    blockers = self._assets.deletion_blockers(
                        impact, force_public, revoke_inbound, locale,
                    )
                    if blockers:
                        raise AssetDeletionBlockedError(
                            msg=localized(
                                "The user has assets that must be handled: {blockers}",
                                blockers=";".join(blockers),
                            ),
                            impact=impact,
                            remediation=self._assets.delete_block_remediation(locale),
                        )
            disposed = {
                "bots_archived_transferred": 0,
                "mcp_servers_disabled_transferred": 0,
                "a2a_servers_disabled_transferred": 0,
                "skills_archived": 0,
                "inbound_clients_revoked": 0,
            }
            if self._assets.has_assets(impact):
                disposed = await self._assets.dispose_owned_assets(
                    uow, user, operator_id, archive_assets, force_public, revoke_inbound,
                )
            try:
                await uow.user.delete_by_id(user_id)
            except IntegrityError as exc:
                # 外键 RESTRICT 兜底: 预检后并发新增资产时, 数据库会拒绝删除,
                # 这里转成可读 409 而不是把 IntegrityError 冒到接口层变成 500
                await uow.rollback()
                logger.warning(
                    "admin_audit action=delete_user_blocked operator=%s target=%s reason=fk_restrict",
                    operator_id, user_id,
                )
                raise AssetDeletionBlockedError(
                    msg="The user is still referenced by assets (database foreign key constraint), so the deletion was blocked; transfer or archive the related assets and try again",
                    impact=impact,
                    remediation=self._assets.delete_block_remediation(),
                ) from exc

        logger.info(
            "admin_audit action=delete_user operator=%s target=%s impact=%s disposed=%s",
            operator_id, user_id,
            json.dumps(impact.model_dump(), ensure_ascii=False, separators=(",", ":")),
            json.dumps(disposed, ensure_ascii=False, separators=(",", ":")),
        )
        return disposed

    async def list_user_sessions(
        self, user_id: str, operator: User,
    ) -> List[Session]:
        """获取指定用户的任务会话列表(超管/平台管理员用户管理页查看)

        复用session仓库get_all_by_user(DB级user_id过滤+轻量列,含空会话过滤),
        与用户自身会话列表口径一致;仅展示列表信息,不含events/files大字段。
        平台管理员不可查看超级管理员用户的会话列表。

        Args:
            user_id: 用户 ID
            operator: 发起查询的管理员
        """
        async with self._uow_factory() as uow:
            user = await uow.user.get_by_id(user_id)
            if not user:
                raise NotFoundError(localized("User [{user_id}] not found", user_id=user_id))
            if user.role is UserRole.SUPER_ADMIN and operator.role is not UserRole.SUPER_ADMIN:
                raise ForbiddenError("You cannot view the sessions of a super administrator")
            return await uow.session.get_all_by_user(user_id)

    # ==================== 内部工具方法 ====================

    @staticmethod
    async def _platform_role_names(uow) -> Dict[str, str]:
        """读取平台角色显示名映射

        Args:
            uow: 工作单元

        Returns:
            角色 key → 显示名（角色表缺失时为空字典，前端回退内置文案）
        """
        roles = await uow.access_control.list_platform_roles()
        return {role.key: role.name for role in roles}

    @staticmethod
    def _check_super_admin_protection(user: User) -> None:
        """超管保护: 超管用户不可被修改/删除"""
        settings = get_settings()
        if user.role == UserRole.SUPER_ADMIN or user.phone == settings.super_admin_phone:
            raise BadRequestError("Super administrator accounts cannot be modified or deleted")

    @staticmethod
    def _user_to_item(user: User, role_names: Optional[Dict[str, str]] = None) -> AdminUserItem:
        """User领域模型转管理端列表项

        Args:
            user: 用户领域模型
            role_names: 平台角色显示名映射（key → name），可空
        """
        return AdminUserItem(
            user_id=user.id,
            username=user.username,
            phone=user.phone,
            role=user.role.value,
            role_name=(role_names or {}).get(user.role.value),
            is_active=user.is_active,
            display_name=user.display_name,
            avatar=user.avatar,
            email=user.email,
            created_at=user.created_at.isoformat() if user.created_at else None,
        )
