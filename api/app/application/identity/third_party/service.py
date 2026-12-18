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

"""第三方账号登录、绑定与解绑应用服务。

编排 state/PKCE 的一次性校验、平台适配器调用、本地用户开通与绑定保护；
平台差异全部由 `ThirdPartyAuthProvider` 适配器承担，本层不出现平台名分支。
"""
import json
import logging
import secrets
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Tuple

from app.application.app_config.service import AppConfigService
from app.application.errors.exceptions import (
    BadRequestError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ServiceUnavailableError,
    TooManyRequestsError,
)
from app.application.identity.registration.service import RegistrationService
from app.core.config import Settings, get_settings
from app.core.features import is_third_party_login_enabled
from app.core.security import create_token_pair, hash_password
from app.domain.identity.models.third_party import (
    SUBJECT_TYPE_OPENID,
    SUBJECT_TYPE_UNIONID,
    ExternalProfile,
    IdentityProvider,
    ThirdPartyIntent,
    UserIdentity,
)
from app.domain.identity.models.user import User, UserRole
from app.domain.identity.models.user_contact import UserContact
from app.domain.identity.oidc_context import generate_pkce_pair, resolve_callback_uri
from app.domain.ports.identity.third_party import ThirdPartyAuthProvider
from app.domain.ports.storage.uow import IUnitOfWork

logger = logging.getLogger(__name__)

_STATE_KEY_PREFIX = "third_party_login_state:"
_PENDING_KEY_PREFIX = "third_party_pending_registration:"
_PENDING_TTL_SECONDS = 900
_RATE_KEY_PREFIX = "third_party_callback_rl:"
# 回调限流：同一 provider + IP 每窗口最多请求次数
_RATE_LIMIT_MAX = 20
_RATE_LIMIT_WINDOW_SECONDS = 60
# 用户名兜底长度上限，留出唯一化后缀空间
_USERNAME_MAX_LENGTH = 200

# 错误文案（英文源，由全局异常处理器按请求语言渲染）
_MSG_STATE_EXPIRED = "Your sign-in or link request has expired, please start again"
_MSG_BIND_INVALID = "The link request is invalid, please start again from settings"
_MSG_IDENTITY_TAKEN = "This third-party account has already been linked to another user"
_MSG_IDENTITY_DUPLICATE = "This account has already linked another identity for this provider; unlink it first"
_MSG_LAST_METHOD = "Please set a password or link another sign-in method first"
_MSG_USER_DISABLED = "The user has been disabled, please contact an administrator"
_MSG_PROVIDER_UNAVAILABLE = "This sign-in method is unavailable"
_MSG_ACCOUNT_INVALID = "The linked third-party account is invalid, please contact an administrator"
_MSG_RATE_LIMITED = "Too many requests, please try again later"


@dataclass(frozen=True)
class ThirdPartyLoginResult:
    """登录意图结果"""

    user: User
    access_token: str
    refresh_token: str


@dataclass(frozen=True)
class ThirdPartyBindResult:
    """绑定意图结果"""

    provider_code: str
    subject_masked: str


@dataclass(frozen=True)
class ThirdPartyRegistrationRequiredResult:
    """首次登录需先验证联系方式的结果(尚未创建用户/绑定/令牌)"""

    pending_token: str
    contact_requirement: str
    expires_in: int


ThirdPartyCompleteResult = (
    ThirdPartyLoginResult | ThirdPartyBindResult | ThirdPartyRegistrationRequiredResult
)


class _PendingRegistrationRequired(Exception):
    """内部信号: 首次第三方登录必须补验证联系方式"""

    def __init__(self, requirement: str) -> None:
        self.requirement = requirement
        super().__init__(requirement)


def mask_subject(subject: str) -> str:
    """脱敏平台主体，仅保留首尾便于用户辨认

    Args:
        subject: 平台主体
    """
    value = subject or ""
    if len(value) <= 6:
        return "***"
    return f"{value[:3]}***{value[-3:]}"


class ThirdPartyLoginService:
    """第三方登录用例编排"""

    def __init__(
            self,
            uow_factory: Callable[[], IUnitOfWork],
            app_config_service: AppConfigService,
            redis_client: Optional[Any] = None,
            settings: Optional[Settings] = None,
            provider_resolver: Optional[Callable[[str], Optional[ThirdPartyAuthProvider]]] = None,
            registration_service: Optional[RegistrationService] = None,
            subscription_grant_service: Optional[Any] = None,
    ) -> None:
        """构造函数

        Args:
            uow_factory: 工作单元工厂
            app_config_service: 应用配置服务(读取后台登录方式总闸)
            redis_client: Redis 客户端(默认惰性获取全局单例)
            settings: 配置(默认取全局单例)
            provider_resolver: 平台适配器解析函数(由组合根注入)
            registration_service: 复用邮箱验证码与摘要校验的注册服务
            subscription_grant_service: 注册赠送积分服务(可空)
        """
        self._uow_factory = uow_factory
        self._app_config_service = app_config_service
        self._redis_client = redis_client
        self._settings = settings
        self._provider_resolver = provider_resolver
        self._registration_service = registration_service
        self._subscription_grant_service = subscription_grant_service

    @property
    def _config(self) -> Settings:
        """当前配置(延迟读取,便于测试注入)"""
        return self._settings or get_settings()

    def _redis(self) -> Any:
        """惰性获取 Redis 客户端"""
        if self._redis_client is None:
            from app.domain.ports.runtime.providers import get_redis
            self._redis_client = get_redis()
        return self._redis_client

    def _resolve_adapter(self, code: str) -> Optional[ThirdPartyAuthProvider]:
        """解析平台适配器（未注入解析函数时视为不支持的平台）

        Args:
            code: 平台标识
        """
        if self._provider_resolver is None:
            return None
        return self._provider_resolver(code)

    async def is_user_side_enabled(self) -> bool:
        """判断用户侧第三方能力是否开放(环境开关 + 后台总闸)"""
        if not is_third_party_login_enabled():
            return False
        auth_config = await self._app_config_service.get_auth_config()
        return bool(auth_config.third_party_enabled)

    async def ensure_user_side_enabled(self) -> None:
        """用户侧能力关闭时按接口不存在处理

        Raises:
            NotFoundError: 任一全局门关闭
        """
        if not await self.is_user_side_enabled():
            raise NotFoundError(_MSG_PROVIDER_UNAVAILABLE)

    async def list_enabled_providers(self) -> List[IdentityProvider]:
        """列出已启用且已注册适配器的平台

        Returns:
            按 sort_order、code 升序的平台配置
        """
        async with self._uow_factory() as uow:
            providers = await uow.identity_provider.get_all()
        return [
            p for p in providers
            if p.enabled and self._resolve_adapter(p.code) is not None
        ]

    async def build_authorize(
            self,
            code: str,
            intent: ThirdPartyIntent,
            current_user_id: Optional[str],
            callback_uri: Optional[str] = None,
            origin: Optional[str] = None,
            referer: Optional[str] = None,
    ) -> Tuple[str, str]:
        """构建平台授权地址并写入一次性 state

        Args:
            code: 平台标识
            intent: 授权意图
            current_user_id: 当前登录用户(仅 bind 意图使用)
            callback_uri: 前端显式上报的回调地址
            origin: 请求 Origin 头
            referer: 请求 Referer 头

        Returns:
            (authorize_url, callback_url)

        Raises:
            NotFoundError: 用户侧能力关闭、平台不存在或已禁用
            BadRequestError: bind 意图缺少登录态
            ServiceUnavailableError: 回调地址未配置或 state 写入失败
        """
        await self.ensure_user_side_enabled()
        provider = await self._get_enabled_provider(code)
        adapter = self._resolve_adapter(provider.code)
        if adapter is None:
            raise NotFoundError(_MSG_PROVIDER_UNAVAILABLE)

        if intent is ThirdPartyIntent.BIND and not current_user_id:
            raise BadRequestError(_MSG_BIND_INVALID)

        try:
            redirect_uri = resolve_callback_uri(
                callback_uri=callback_uri, origin=origin, referer=referer,
                settings=self._config,
            )
        except ValueError as e:
            logger.error("third-party callback uri resolve failed: %s", e)
            raise ServiceUnavailableError("The sign-in service is temporarily unavailable, please try again later")

        state = secrets.token_urlsafe(32)
        payload: Dict[str, Any] = {
            "intent": intent.value,
            "provider_code": provider.code,
            "redirect_uri": redirect_uri,
        }
        code_challenge: Optional[str] = None
        if adapter.supports_pkce:
            code_verifier, code_challenge = generate_pkce_pair()
            payload["code_verifier"] = code_verifier
        if intent is ThirdPartyIntent.BIND:
            payload["user_id"] = current_user_id

        try:
            await self._redis().client.set(
                f"{_STATE_KEY_PREFIX}{state}",
                json.dumps(payload),
                ex=self._config.oidc_state_ttl_seconds,
            )
        except Exception as e:
            logger.error("third-party state persistence failed: %s", e)
            raise ServiceUnavailableError("The sign-in service is temporarily unavailable, please try again later")

        authorize_url = adapter.build_authorize_url(
            provider, redirect_uri, state, code_challenge,
        )
        return authorize_url, redirect_uri

    async def complete(
            self,
            provider_code: str,
            authorization_code: str,
            state: Optional[str],
    ) -> ThirdPartyCompleteResult:
        """完成第三方回调：一次性消费 state 并按意图登录或绑定

        Args:
            provider_code: 平台标识（回调路径中的平台 code）
            authorization_code: 第三方返回的授权码
            state: 授权请求中生成的一次性状态

        Returns:
            登录结果或绑定结果

        Raises:
            NotFoundError: 用户侧能力关闭、平台不存在或已禁用
            BadRequestError: state 缺失/失效/重放、平台兑换失败
            ConflictError: 第三方主体已绑定其他用户
            ForbiddenError: 账号被禁用
        """
        await self.ensure_user_side_enabled()
        if not state:
            raise BadRequestError(_MSG_STATE_EXPIRED)

        payload = await self._consume_state(state)
        if payload is None:
            raise BadRequestError(_MSG_STATE_EXPIRED)

        payload_provider_code = str(payload.get("provider_code") or "")
        if payload_provider_code != provider_code:
            raise BadRequestError(_MSG_STATE_EXPIRED)
        provider = await self._get_enabled_provider(provider_code)
        adapter = self._resolve_adapter(provider.code)
        if adapter is None:
            raise NotFoundError(_MSG_PROVIDER_UNAVAILABLE)

        profile = await self._fetch_profile(
            adapter=adapter,
            provider=provider,
            code=authorization_code,
            redirect_uri=str(payload.get("redirect_uri") or ""),
            code_verifier=payload.get("code_verifier"),
        )

        intent = payload.get("intent")
        if intent == ThirdPartyIntent.BIND.value:
            user_id = payload.get("user_id")
            if not user_id:
                raise BadRequestError(_MSG_BIND_INVALID)
            return await self._bind(str(user_id), profile)

        return await self._login(profile)

    async def list_bindings(self, user_id: str) -> List[Dict[str, Any]]:
        """查询用户已关联的第三方账号

        Args:
            user_id: 用户 ID

        Returns:
            绑定视图列表（display_name / icon_url 来自平台配置）
        """
        await self.ensure_user_side_enabled()
        async with self._uow_factory() as uow:
            identities = await uow.user_identity.list_by_user(user_id)
            providers = {p.code: p for p in await uow.identity_provider.get_all()}
        views: List[Dict[str, Any]] = []
        for identity in identities:
            provider = providers.get(identity.provider_code)
            views.append({
                "id": identity.id,
                "provider_code": identity.provider_code,
                "display_name": provider.display_name if provider else identity.provider_code,
                "icon_url": provider.icon_url if provider else None,
                "username": identity.username,
                "avatar": identity.avatar,
                "bound_at": identity.bound_at.isoformat() if identity.bound_at else None,
                "last_login_at": identity.last_login_at.isoformat() if identity.last_login_at else None,
                "subject_masked": mask_subject(identity.subject),
            })
        return views

    async def unbind(self, user_id: str, binding_id: str) -> None:
        """解绑第三方账号，保留至少一种可用登录方式

        Args:
            user_id: 当前用户 ID
            binding_id: 绑定主键

        Raises:
            NotFoundError: 用户侧能力关闭或绑定不存在/不属于当前用户
            ForbiddenError: 解绑后没有任何可用登录方式
        """
        await self.ensure_user_side_enabled()
        async with self._uow_factory() as uow:
            # 锁定用户行，串行化并发解绑，避免同时移除最后一种方式
            user = await uow.user.get_by_id_for_update(user_id)
            if not user:
                raise NotFoundError(_MSG_ACCOUNT_INVALID)
            identity = await uow.user_identity.get_by_id(binding_id)
            if not identity or identity.user_id != user_id:
                raise NotFoundError(_MSG_ACCOUNT_INVALID)

            has_password = bool(user.hashed_password)
            has_sso = bool(user.sso_user_id)
            other_third_party = await uow.user_identity.count_by_user(user_id) > 1
            if not (has_password or has_sso or other_third_party):
                raise ForbiddenError(_MSG_LAST_METHOD)

            await uow.user_identity.delete(binding_id)
        logger.info("third-party identity unbound: user=%s provider=%s", user_id, identity.provider_code)

    async def enforce_callback_rate_limit(self, provider_code: str, client_ip: str) -> None:
        """按 provider + IP 的固定窗口限流

        Args:
            provider_code: 平台标识
            client_ip: 客户端 IP

        Raises:
            TooManyRequestsError: 超出窗口内允许的回调次数
            ServiceUnavailableError: Redis 不可用（安全优先，不降级放行）
        """
        key = f"{_RATE_KEY_PREFIX}{provider_code}:{client_ip or 'unknown'}"
        try:
            client = self._redis().client
            current = await client.incr(key)
            if current == 1:
                await client.expire(key, _RATE_LIMIT_WINDOW_SECONDS)
        except Exception as e:
            logger.error("third-party callback rate limit unavailable: %s", e)
            raise ServiceUnavailableError("The sign-in service is temporarily unavailable, please try again later")
        if current > _RATE_LIMIT_MAX:
            logger.warning("third-party callback rate limited: provider=%s", provider_code)
            raise TooManyRequestsError(_MSG_RATE_LIMITED)

    # ==================== 内部实现 ====================

    async def _get_enabled_provider(self, code: str) -> IdentityProvider:
        """读取并校验平台配置

        Args:
            code: 平台标识

        Raises:
            NotFoundError: 平台不存在或已禁用
        """
        async with self._uow_factory() as uow:
            provider = await uow.identity_provider.get_by_code((code or "").strip().lower())
        if not provider or not provider.enabled:
            raise NotFoundError(_MSG_PROVIDER_UNAVAILABLE)
        return provider

    async def _fetch_profile(
            self,
            adapter: ThirdPartyAuthProvider,
            provider: IdentityProvider,
            code: str,
            redirect_uri: str,
            code_verifier: Optional[str],
    ) -> ExternalProfile:
        """交换令牌并拉取归一化资料

        Args:
            adapter: 平台适配器
            provider: 平台配置
            code: 授权码
            redirect_uri: 发起授权时的回调地址
            code_verifier: PKCE verifier

        Raises:
            BadRequestError: 平台拒绝兑换或资料缺少主体
        """
        try:
            token = await adapter.exchange_code(provider, code, redirect_uri, code_verifier)
            return await adapter.fetch_profile(provider, token)
        except ValueError as e:
            logger.warning("third-party profile fetch failed: provider=%s err=%s", provider.code, e)
            raise BadRequestError("Third-party sign-in failed, please try again")

    async def _login(self, profile: ExternalProfile) -> ThirdPartyCompleteResult:
        """登录意图：命中绑定则登录，未命中则按联系方式策略建号或进入补验证

        Args:
            profile: 归一化外部资料

        Raises:
            ForbiddenError: 用户被禁用
        """
        for attempt in (0, 1):
            try:
                user, access_token, refresh_token = await self._login_once(profile)
                break
            except _PendingRegistrationRequired as pending:
                return await self._start_pending_registration(profile, pending.requirement)
            except ConflictError:
                # 并发首次登录：唯一约束冲突后回查，重试一次即可命中已有绑定
                if attempt == 1:
                    raise
                logger.info("third-party concurrent enrollment retry: provider=%s", profile.provider_code)
        else:  # pragma: no cover - 循环必然 break 或 raise
            raise ConflictError(_MSG_IDENTITY_TAKEN)

        if not user.is_active:
            raise ForbiddenError(_MSG_USER_DISABLED)
        logger.info("third-party login succeeded: user=%s provider=%s", user.id, profile.provider_code)
        return ThirdPartyLoginResult(
            user=user, access_token=access_token, refresh_token=refresh_token,
        )

    async def _login_once(
            self, profile: ExternalProfile,
    ) -> Tuple[User, str, str]:
        """单次登录事务

        Args:
            profile: 归一化外部资料

        Returns:
            (User, access_token, refresh_token)
        """
        now = datetime.now()
        async with self._uow_factory() as uow:
            identity = await self._resolve_identity(uow, profile)
            if identity:
                user = await uow.user.get_by_id(identity.user_id)
                if not user:
                    raise BadRequestError(_MSG_ACCOUNT_INVALID)
                self._apply_profile(identity, profile)
                identity.last_login_at = now
                user.display_name = profile.username or user.display_name
                user.avatar = profile.avatar or user.avatar
                user.email = profile.email or user.email
                await uow.user.save(user)
                await uow.user_identity.save(identity)
            else:
                auth_config = await self._app_config_service.get_auth_config()
                if not auth_config.registration_enabled or not auth_config.third_party_registration_enabled:
                    raise BadRequestError("Third-party registration is disabled")
                if auth_config.third_party_contact_requirement != "none":
                    raise _PendingRegistrationRequired(auth_config.third_party_contact_requirement)
                user = await self._create_user(uow, profile)
                identity = UserIdentity(
                    user_id=user.id,
                    provider_code=profile.provider_code,
                    subject=profile.subject,
                    subject_type=profile.subject_type,
                    username=profile.username,
                    email=profile.email,
                    avatar=profile.avatar,
                    raw_profile=profile.raw_profile,
                    bound_at=now,
                    last_login_at=now,
                )
                await uow.user_identity.save(identity)
                logger.info(
                    "third-party auto-registered user: user=%s provider=%s",
                    user.id, profile.provider_code,
                )
                await self._grant_signup(user.id)

        access_token, refresh_token = create_token_pair(user.id, user.auth_version)
        return user, access_token, refresh_token

    async def _bind(self, user_id: str, profile: ExternalProfile) -> ThirdPartyBindResult:
        """绑定意图：只绑定当前用户，不建号、不签发令牌

        Args:
            user_id: 发起授权时的已认证用户
            profile: 归一化外部资料

        Raises:
            BadRequestError: 用户不存在
            ConflictError: 第三方主体已属他人或该平台已有其他绑定
        """
        now = datetime.now()
        async with self._uow_factory() as uow:
            user = await uow.user.get_by_id(user_id)
            if not user:
                raise BadRequestError(_MSG_BIND_INVALID)

            identity = await self._resolve_identity(uow, profile)
            if identity:
                if identity.user_id != user_id:
                    raise ConflictError(_MSG_IDENTITY_TAKEN)
                self._apply_profile(identity, profile)
                await uow.user_identity.save(identity)
                return ThirdPartyBindResult(
                    provider_code=profile.provider_code,
                    subject_masked=mask_subject(identity.subject),
                )

            existing = await uow.user_identity.get_by_user_and_provider(user_id, profile.provider_code)
            if existing:
                raise ConflictError(_MSG_IDENTITY_DUPLICATE)

            identity = UserIdentity(
                user_id=user_id,
                provider_code=profile.provider_code,
                subject=profile.subject,
                subject_type=profile.subject_type,
                username=profile.username,
                email=profile.email,
                avatar=profile.avatar,
                raw_profile=profile.raw_profile,
                bound_at=now,
                last_login_at=now,
            )
            await uow.user_identity.save(identity)

        logger.info("third-party identity bound: user=%s provider=%s", user_id, profile.provider_code)
        return ThirdPartyBindResult(
            provider_code=profile.provider_code,
            subject_masked=mask_subject(profile.subject),
        )

    async def _resolve_identity(
            self, uow: IUnitOfWork, profile: ExternalProfile,
    ) -> Optional[UserIdentity]:
        """按主体查找绑定，并处理微信 openid → unionid 原地升级

        Args:
            uow: 工作单元
            profile: 归一化外部资料

        Returns:
            已存在的绑定；不存在返回 None

        Raises:
            ConflictError: unionid 已属其他用户而 openid 旧绑定属于当前会话的另一用户
        """
        identity = await uow.user_identity.get_by_subject(
            profile.provider_code, profile.subject_type, profile.subject,
        )
        if profile.subject_type != SUBJECT_TYPE_UNIONID:
            return identity

        legacy_openid = profile.raw_profile.get("openid")
        if not legacy_openid:
            return identity
        legacy = await uow.user_identity.get_by_subject(
            profile.provider_code, SUBJECT_TYPE_OPENID, str(legacy_openid),
        )
        if not legacy:
            return identity
        if identity and identity.user_id != legacy.user_id:
            raise ConflictError(_MSG_IDENTITY_TAKEN)
        if identity:
            return identity

        # 原地升级旧 openid 绑定为 unionid，不产生第二条记录
        legacy.subject = profile.subject
        legacy.subject_type = profile.subject_type
        return legacy

    @staticmethod
    def _apply_profile(identity: UserIdentity, profile: ExternalProfile) -> None:
        """用最新外部资料刷新绑定展示字段

        Args:
            identity: 绑定关系
            profile: 归一化外部资料
        """
        identity.username = profile.username
        identity.email = profile.email
        identity.avatar = profile.avatar
        identity.raw_profile = profile.raw_profile

    async def _create_user(self, uow: IUnitOfWork, profile: ExternalProfile) -> User:
        """创建第三方自动注册用户

        Args:
            uow: 工作单元
            profile: 归一化外部资料

        Raises:
            ConflictError: 用户名或绑定唯一约束冲突
        """
        base_name = (profile.username or f"{profile.provider_code}_{profile.subject}")[:_USERNAME_MAX_LENGTH]
        username = base_name
        if await uow.user.get_by_username(username):
            username = f"{base_name}_{secrets.token_hex(3)}"
        user = User(
            username=username,
            phone="",
            hashed_password="",
            role=UserRole.USER,
            is_active=True,
            display_name=profile.username,
            avatar=profile.avatar,
            email=profile.email,
        )
        await uow.user.save(user)
        return user

    async def _start_pending_registration(
            self, profile: ExternalProfile, requirement: str,
    ) -> ThirdPartyRegistrationRequiredResult:
        """保存待补验证的第三方资料，不创建用户或绑定

        Args:
            profile: 归一化外部资料
            requirement: 联系方式策略

        Raises:
            BadRequestError: 当前策略要求手机号，但手机验证方式已停用
            ServiceUnavailableError: 待验证状态写入失败
        """
        if requirement == "phone":
            raise BadRequestError("Phone verification is unavailable, please contact an administrator")
        token = secrets.token_urlsafe(32)
        payload: Dict[str, Any] = {
            "provider_code": profile.provider_code,
            "subject": profile.subject,
            "subject_type": profile.subject_type,
            "username": profile.username,
            "email": profile.email,
            "avatar": profile.avatar,
            "raw_profile": profile.raw_profile,
            "contact_requirement": requirement,
        }
        try:
            await self._redis().client.set(
                f"{_PENDING_KEY_PREFIX}{token}",
                json.dumps(payload),
                ex=_PENDING_TTL_SECONDS,
            )
        except Exception as e:
            logger.error("third-party pending registration persistence failed: %s", e)
            raise ServiceUnavailableError(
                "The sign-in service is temporarily unavailable, please try again later",
            )
        return ThirdPartyRegistrationRequiredResult(
            pending_token=token,
            contact_requirement=requirement,
            expires_in=_PENDING_TTL_SECONDS,
        )

    async def request_registration_challenge(
            self, pending_token: str, channel: str, address: str,
    ) -> Dict[str, Any]:
        """向待注册的第三方用户发送联系方式验证码

        Args:
            pending_token: 回调返回的一次性待注册凭据
            channel: 联系方式渠道（当前仅 email）
            address: 目标邮箱

        Returns:
            公开挑战元数据

        Raises:
            BadRequestError: 待注册状态失效、渠道不可用或策略不匹配
        """
        pending = await self._read_pending(pending_token)
        if not pending:
            raise BadRequestError("The registration request has expired, please sign in again")
        if not self._channel_allowed(str(pending.get("contact_requirement") or ""), channel):
            raise BadRequestError("This contact method is not available for registration")
        if channel != "email":
            raise BadRequestError("This contact method is not available for registration")
        if self._registration_service is None:  # pragma: no cover - 组合根必然注入
            raise ServiceUnavailableError(
                "The sign-in service is temporarily unavailable, please try again later",
            )
        return await self._registration_service.send_verification_code(
            address, "third_party_registration",
        )

    async def complete_registration(
            self,
            pending_token: str,
            challenge_id: str,
            address: str,
            verification_code: str,
            username: str,
            password: str,
    ) -> ThirdPartyLoginResult:
        """验证联系方式后在同一事务内创建用户、联系方式与第三方绑定

        Args:
            pending_token: 回调返回的一次性待注册凭据
            challenge_id: 验证码挑战 ID
            address: 验证邮箱
            verification_code: 验证码
            username: 期望用户名（冲突时自动加后缀）
            password: 登录密码

        Returns:
            登录结果（签发令牌）

        Raises:
            BadRequestError: 待注册状态或验证码失效、密码不合法
            ConflictError: 邮箱或第三方身份已被占用
        """
        pending = await self._read_pending(pending_token)
        if not pending:
            raise BadRequestError("The registration request has expired, please sign in again")
        requirement = str(pending.get("contact_requirement") or "")
        if not self._channel_allowed(requirement, "email"):
            raise BadRequestError("This contact method is not available for registration")
        if self._registration_service is None:  # pragma: no cover - 组合根必然注入
            raise ServiceUnavailableError(
                "The sign-in service is temporarily unavailable, please try again later",
            )
        normalized = await self._registration_service.verify_verification_code(
            challenge_id, address, verification_code, "third_party_registration",
        )
        if not normalized:
            raise BadRequestError("The verification code is invalid or expired")
        if not password or len(password) < 8:
            raise BadRequestError("Set a password with at least 8 characters")

        provider_code = str(pending.get("provider_code") or "")
        now = datetime.now()
        async with self._uow_factory() as uow:
            if await uow.user_contact.get_by_value("email", normalized):
                raise ConflictError("Unable to create account with the supplied details")
            identity = await uow.user_identity.get_by_subject(
                provider_code,
                str(pending.get("subject_type") or ""),
                str(pending.get("subject") or ""),
            )
            if identity:
                raise ConflictError(_MSG_IDENTITY_TAKEN)
            user = User(
                username=await self._unique_username(uow, username, provider_code, pending),
                phone="",
                email=normalized,
                hashed_password=hash_password(password),
                role=UserRole.USER,
                is_active=True,
                display_name=pending.get("username"),
                avatar=pending.get("avatar"),
            )
            await uow.user.save(user)
            await uow.user_contact.save(UserContact(
                user_id=user.id,
                channel="email",
                normalized_value=normalized,
                verified_at=now,
            ))
            await uow.user_identity.save(UserIdentity(
                user_id=user.id,
                provider_code=provider_code,
                subject=str(pending.get("subject") or ""),
                subject_type=str(pending.get("subject_type") or ""),
                username=pending.get("username"),
                email=pending.get("email"),
                avatar=pending.get("avatar"),
                raw_profile=pending.get("raw_profile") or {},
                bound_at=now,
                last_login_at=now,
            ))

        await self._delete_pending(pending_token)
        await self._grant_signup(user.id)
        access_token, refresh_token = create_token_pair(user.id, user.auth_version)
        logger.info(
            "third-party registration completed: user=%s provider=%s", user.id, provider_code,
        )
        return ThirdPartyLoginResult(
            user=user, access_token=access_token, refresh_token=refresh_token,
        )

    async def _grant_signup(self, user_id: str) -> None:
        """为新注册用户发放赠送积分（失败仅告警，不阻断注册）

        Args:
            user_id: 新用户 ID
        """
        if self._subscription_grant_service is None:
            return
        try:
            await self._subscription_grant_service.grant_signup(user_id)
        except Exception as exc:
            logger.warning(
                "signup credit grant failed (non-blocking): user=%s err=%s", user_id, exc,
            )

    @staticmethod
    def _channel_allowed(requirement: str, channel: str) -> bool:
        """判断渠道是否满足联系方式策略

        Args:
            requirement: none/phone/email/phone_or_email
            channel: phone/email
        """
        if requirement == "email":
            return channel == "email"
        if requirement == "phone":
            return channel == "phone"
        if requirement == "phone_or_email":
            return channel in ("phone", "email")
        return False

    async def _unique_username(
            self,
            uow: IUnitOfWork,
            requested: str,
            provider_code: str,
            pending: Dict[str, Any],
    ) -> str:
        """生成不冲突的用户名（用户输入优先，冲突时加随机后缀）"""
        base_name = (requested or pending.get("username") or f"{provider_code}_user")[:_USERNAME_MAX_LENGTH]
        if not await uow.user.get_by_username(base_name):
            return base_name
        candidate = f"{base_name}_{secrets.token_hex(3)}"[:_USERNAME_MAX_LENGTH]
        while await uow.user.get_by_username(candidate):
            candidate = f"{base_name}_{secrets.token_hex(3)}"[:_USERNAME_MAX_LENGTH]
        return candidate

    async def _read_pending(self, pending_token: str) -> Optional[Dict[str, Any]]:
        """读取待注册状态（不消费，允许验证码输错后重试）

        Args:
            pending_token: 一次性待注册凭据

        Raises:
            ServiceUnavailableError: Redis 不可用（安全优先，不降级放行）
        """
        if not pending_token:
            return None
        try:
            raw = await self._redis().client.get(f"{_PENDING_KEY_PREFIX}{pending_token}")
        except Exception as e:
            logger.error("third-party pending registration read failed: %s", e)
            raise ServiceUnavailableError(
                "The sign-in service is temporarily unavailable, please try again later",
            )
        if not raw:
            return None
        try:
            payload = json.loads(raw)
        except (TypeError, ValueError):
            return None
        return payload if isinstance(payload, dict) else None

    async def _delete_pending(self, pending_token: str) -> None:
        """尽力删除待注册状态，失败不影响已完成的注册"""
        try:
            await self._redis().client.delete(f"{_PENDING_KEY_PREFIX}{pending_token}")
        except Exception as e:
            logger.warning("third-party pending registration cleanup failed: %s", e)

    async def _consume_state(self, state: str) -> Optional[Dict[str, Any]]:
        """一次性读取并删除 state

        Args:
            state: 一次性状态

        Returns:
            state 负载；不存在/过期/格式错误返回 None

        Raises:
            ServiceUnavailableError: Redis 不可用（安全优先，不降级跳过校验）
        """
        key = f"{_STATE_KEY_PREFIX}{state}"
        try:
            client = self._redis().client
            raw = await client.getdel(key)
        except AttributeError:
            client = self._redis().client
            raw = await client.get(key)
            if raw:
                await client.delete(key)
        except Exception as e:
            logger.error("third-party state read failed: %s", e)
            raise ServiceUnavailableError("The sign-in service is temporarily unavailable, please try again later")

        if not raw:
            return None
        try:
            payload = json.loads(raw)
        except (TypeError, ValueError) as e:
            logger.warning("third-party state malformed: %s", e)
            return None
        return payload if isinstance(payload, dict) else None
