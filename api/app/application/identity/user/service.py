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

"""用户服务 - SSO 用户开通/登出/刷新令牌/查询

OIDC 登录完成后由本服务负责:
1. 按 `issuer#sub` / 手机号匹配本地用户
2. 未匹配时自动注册(超管手机号直接启用,其余新用户待管理员启用)
3. 生成本项目 JWT 令牌对(access_token + refresh_token)
"""
import logging
from typing import Optional, Tuple, Callable

from app.application.errors.exceptions import BadRequestError, NotFoundError
from app.core.security import (
    create_token_pair, decode_token,
    token_auth_version,
    verify_password,
    TokenBlacklist,
)
from app.domain.identity.models.user import User, UserRole
from app.domain.ports.storage.uow import IUnitOfWork
from app.domain.identity.models.oidc import OidcUserClaims
from app.core.config import get_settings

logger = logging.getLogger(__name__)


class UserService:
    """用户服务"""

    def __init__(
            self,
            uow_factory: Callable[[], IUnitOfWork],
            token_blacklist: TokenBlacklist,
    ) -> None:
        """构造函数,完成用户服务初始化

        Args:
            uow_factory: 工作单元工厂(用于创建独立的UoW实例)
            token_blacklist: 令牌黑名单(用于登出令牌失效管理)
        """
        self._uow_factory = uow_factory
        self._token_blacklist = token_blacklist

    async def login_with_sso_user(self, claims: OidcUserClaims) -> Tuple[User, str, str]:
        """完成 OIDC 用户的本地开通并签发 JWT

        流程:
        1. 匹配或创建本地用户(手机号匹配超管则赋予 SUPER_ADMIN)
        2. 生成 JWT 令牌对

        Args:
            claims: 归一化后的 OIDC 用户信息

        Returns:
            (User, access_token, refresh_token)

        Raises:
            BadRequestError: 用户被禁用或手机号已绑定其他 SSO 身份
        """
        user = await self._upsert_user_from_sso(claims)
        if not user.is_active:
            raise BadRequestError("The user has been disabled, please contact an administrator")

        access_token, refresh_token = create_token_pair(user.id, user.auth_version)
        logger.info(f"SSO login succeeded: {user.username}(role={user.role.value})")
        return user, access_token, refresh_token

    async def password_login(self, phone: str, password: str) -> Tuple[User, str, str]:
        """手机号+密码登录, 返回(用户, 访问令牌, 刷新令牌)

        仅对管理员已初始化密码的账户生效(SSO自动注册用户无密码)。
        该方式不经过 OIDC 授权流程, 因此不缓存统一身份认证 token。

        Args:
            phone: 手机号
            password: 明文密码

        Returns:
            (User, access_token, refresh_token)

        Raises:
            BadRequestError: 账户不存在/未设置密码/密码错误/账户被禁用
        """
        async with self._uow_factory() as uow:
            user = await uow.user.get_by_phone(phone)

        # 统一错误提示, 避免暴露手机号是否已注册
        if (
            not user
            or not user.hashed_password
            or not verify_password(password, user.hashed_password)
        ):
            raise BadRequestError("Incorrect phone number or password")
        if not user.is_active:
            raise BadRequestError("The user has been disabled, please contact an administrator")

        access_token, refresh_token = create_token_pair(user.id, user.auth_version)
        logger.info(f"phone and password login succeeded: {user.username}(role={user.role.value})")
        return user, access_token, refresh_token

    async def _upsert_user_from_sso(self, claims: OidcUserClaims) -> User:
        """根据 OIDC 用户信息创建或更新本地用户

        匹配策略(优先级从高到低):
        1. 按 `sso_user_id`(issuer#sub)匹配,已登录过的用户
        2. 按 phone 匹配(存量用户迁移: 绑定成功则回填 sso_user_id)
        3. 创建新用户(首次 SSO 登录自动注册)

        角色分配(三级权限体系):
        - phone/username 匹配超管号码 → SUPER_ADMIN 角色
        - 其他新用户 → USER 角色 + is_active=False(需管理员启用)

        Args:
            claims: 归一化后的 OIDC 用户信息

        Returns:
            本地 User 实例

        Raises:
            BadRequestError: 手机号已绑定其他 SSO 身份
        """
        settings = get_settings()
        is_super_admin = (
            claims.mobile == settings.super_admin_phone
            or claims.username == settings.super_admin_phone
        )
        sso_user_id = claims.sso_user_id

        async with self._uow_factory() as uow:
            # 1.按 issuer#sub 匹配
            user = await uow.user.get_by_sso_user_id(sso_user_id)

            # 2.按 phone 匹配存量用户(首次 OIDC 登录迁移旧 SSO 账号)
            if not user and claims.mobile:
                candidate = await uow.user.get_by_phone(claims.mobile)
                if candidate:
                    existing_sso_id = candidate.sso_user_id or ""
                    # 非空且已是 issuer#sub 形式,说明绑定了其他统一身份账号,拒绝覆盖
                    if existing_sso_id and existing_sso_id != sso_user_id and "#" in existing_sso_id:
                        raise BadRequestError("This phone number is already bound to another unified identity account, please contact an administrator")
                    candidate.sso_user_id = sso_user_id
                    user = candidate

            # 3.创建新用户
            if not user:
                username = claims.username or (
                    claims.email.split("@")[0] if claims.email else claims.subject
                )
                existing = await uow.user.get_by_username(username)
                if existing:
                    username = f"{username}_{claims.subject[:8]}"

                user = User(
                    username=username,
                    phone=claims.mobile or "",
                    hashed_password="",  # SSO用户无密码
                    role=UserRole.SUPER_ADMIN if is_super_admin else UserRole.USER,
                    is_active=is_super_admin,  # 超管直接启用,普通用户禁用待管理员审批
                    sso_user_id=sso_user_id,
                    display_name=claims.real_name,
                    avatar=claims.avatar,
                    email=claims.email,
                )
                if is_super_admin:
                    logger.info(f"SSO super admin login: {username}(sso_user_id={sso_user_id})")
                else:
                    logger.info(f"SSO auto-registered new user (disabled, pending admin enablement): {username}(sso_user_id={sso_user_id})")
            else:
                # 更新已有用户的 OIDC 信息
                user.sso_user_id = sso_user_id
                user.display_name = claims.real_name or user.display_name
                user.avatar = claims.avatar or user.avatar
                if claims.mobile:
                    user.phone = claims.mobile
                if claims.email:
                    user.email = claims.email
                # 超管角色同步(确保预播种admin在SSO登录后角色正确)
                if is_super_admin and user.role != UserRole.SUPER_ADMIN:
                    user.role = UserRole.SUPER_ADMIN
                    user.is_active = True  # 超管确保启用

            await uow.user.save(user)

        return user

    async def refresh_tokens(self, refresh_token: str) -> Tuple[str, str]:
        """刷新令牌对, 返回(新访问令牌, 新刷新令牌)

        Args:
            refresh_token: 刷新令牌
        """
        if await self._token_blacklist.is_blacklisted(refresh_token):
            raise BadRequestError("The refresh token is no longer valid, please sign in again")

        payload = decode_token(refresh_token)
        user_id = payload.get("sub")
        if not user_id:
            raise BadRequestError("Invalid refresh token")

        async with self._uow_factory() as uow:
            user = await uow.user.get_by_id(user_id)
        if not user:
            raise NotFoundError("User not found")
        if not user.is_active:
            raise BadRequestError("The user has been disabled")
        if token_auth_version(payload) != user.auth_version:
            raise BadRequestError("The refresh token is no longer valid, please sign in again")

        remaining = TokenBlacklist.get_remaining_seconds(payload)
        await self._token_blacklist.add(refresh_token, remaining)

        new_access, new_refresh = create_token_pair(user.id, user.auth_version)
        logger.info(f"user token refresh succeeded: {user.username}")
        return new_access, new_refresh

    async def logout(self, access_token: str, refresh_token: Optional[str] = None) -> None:
        """用户登出, 将当前令牌加入黑名单

        支持过期令牌登出: 令牌已过期时跳过黑名单(自然失效),登出仍成功。

        Args:
            access_token: 访问令牌
            refresh_token: 刷新令牌
        """
        # access_token加入黑名单(过期则跳过)
        try:
            access_payload = decode_token(access_token)
            remaining = TokenBlacklist.get_remaining_seconds(access_payload)
            if remaining > 0:
                await self._token_blacklist.add(access_token, remaining)
        except Exception as e:
            logger.debug(f"access_token expired or invalid at logout (skipping blacklist): {e}")

        # refresh_token加入黑名单(过期则跳过)
        if refresh_token:
            try:
                refresh_payload = decode_token(refresh_token)
                refresh_remaining = TokenBlacklist.get_remaining_seconds(refresh_payload)
                if refresh_remaining > 0:
                    await self._token_blacklist.add(refresh_token, refresh_remaining)
            except Exception as e:
                logger.debug(f"refresh_token expired or invalid at logout (skipping blacklist): {e}")

        logger.info("user logout succeeded")

    async def get_user_by_id(self, user_id: str) -> Optional[User]:
        """根据用户ID查询用户

        Args:
            user_id: 用户 ID
        """
        async with self._uow_factory() as uow:
            return await uow.user.get_by_id(user_id)