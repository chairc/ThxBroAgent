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

"""邮箱注册与已验证联系方式登录应用服务。"""
import hashlib
import hmac
import logging
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Optional, Tuple

from app.application.admin.settings.email_service import EmailConfigurationService
from app.application.app_config.service import AppConfigService
from app.application.errors.exceptions import BadRequestError, ConflictError, TooManyRequestsError
from app.core.security import create_token_pair, hash_password, verify_password
from app.domain.identity.models.user import User, UserRole
from app.domain.identity.models.user_contact import UserContact
from app.domain.ports.notifications.challenges import VerificationChallenge, VerificationChallengeStore
from app.domain.ports.storage.uow import IUnitOfWork

logger = logging.getLogger(__name__)
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
ACCOUNT_DELETION_PURPOSE = "account_deletion"
_CODE_TTL_SECONDS = 600
_RESEND_SECONDS = 60


class RegistrationService:
    """协调注册策略、邮箱验证码、用户与联系方式"""

    def __init__(
        self,
        uow_factory: Callable[[], IUnitOfWork],
        app_config_service: AppConfigService,
        email_config_service: EmailConfigurationService,
        challenge_store: VerificationChallengeStore,
        digest_secret: bytes,
        subscription_grant_service: Optional[Any] = None,
    ) -> None:
        self._uow_factory = uow_factory
        self._app_config_service = app_config_service
        self._email_config_service = email_config_service
        self._challenge_store = challenge_store
        self._digest_secret = digest_secret
        self._subscription_grant_service = subscription_grant_service

    async def request_challenge(self, channel: str, address: str) -> dict:
        """发送注册验证码，对已存在地址保持通用响应"""
        auth_config = await self._app_config_service.get_auth_config()
        if not auth_config.registration_enabled:
            raise BadRequestError("Registration is disabled")
        if channel != "email" or not auth_config.email_registration_enabled:
            raise BadRequestError("This registration channel is unavailable")
        return await self.send_verification_code(address, "registration")

    async def send_verification_code(self, address: str, purpose: str) -> dict:
        """发送指定用途的一次性邮箱验证码

        Args:
            address: 调用方提供的邮箱地址
            purpose: 验证码用途，用于隔离不同流程的挑战

        Returns:
            不含验证码明文的公开挑战元数据

        Raises:
            BadRequestError: SMTP 不可用或邮箱格式非法
            TooManyRequestsError: 目标地址仍处于重发冷却期
        """
        smtp_status = await self._email_config_service.get_config()
        if not smtp_status.get("has_password"):
            raise BadRequestError("Email verification is unavailable until SMTP is configured")
        normalized = address.strip().casefold()
        if not _EMAIL_RE.fullmatch(normalized):
            raise BadRequestError("Enter a valid email address")

        challenge_id = secrets.token_urlsafe(24)
        code = f"{secrets.randbelow(1_000_000):06d}"
        challenge = VerificationChallenge(
            id=challenge_id,
            channel="email",
            destination=normalized,
            purpose=purpose,
            code_digest=self._digest(purpose, challenge_id, normalized, code),
            expires_at=datetime.now(timezone.utc) + timedelta(seconds=_CODE_TTL_SECONDS),
        )
        if not await self._challenge_store.create(challenge, _RESEND_SECONDS):
            raise TooManyRequestsError("Please wait before requesting another verification code")

        async with self._uow_factory() as uow:
            existing = await uow.user_contact.get_by_value("email", normalized)
        # 注册和第三方绑定只向新地址发信，注销与恢复只向已验证地址发信。
        eligible = existing is None
        if purpose == ACCOUNT_DELETION_PURPOSE:
            eligible = existing is not None and existing.verified_at is not None
        if eligible:
            sender = await self._email_config_service.get_sender()
            await sender.send(
                normalized,
                "Your verification code",
                f"Your verification code is {code}. It expires in 10 minutes.",
            )
        return {
            "challenge_id": challenge_id,
            "expires_in": _CODE_TTL_SECONDS,
            "resend_after": _RESEND_SECONDS,
        }

    async def verify_verification_code(
        self, challenge_id: str, address: str, verification_code: str, purpose: str,
    ) -> str | None:
        """消费指定用途的验证码并返回归一化邮箱地址

        Args:
            challenge_id: 请求验证码时返回的挑战标识
            address: 接收验证码的邮箱地址
            verification_code: 六位数字验证码原文
            purpose: 期望的挑战用途

        Returns:
            挑战有效时返回归一化邮箱，否则返回 None
        """
        normalized = address.strip().casefold()
        if not _EMAIL_RE.fullmatch(normalized):
            return None
        verified = await self._challenge_store.verify(
            challenge_id,
            self._digest(purpose, challenge_id, normalized, verification_code),
        )
        return normalized if verified else None

    async def register(
        self, challenge_id: str, address: str, verification_code: str,
        username: str, password: str, phone: str = "",
    ) -> Tuple[User, str, str]:
        """校验邮箱挑战并创建普通用户与已验证联系方式

        Args:
            challenge_id: 验证码挑战 ID
            address: 邮箱地址
            verification_code: 邮箱验证码
            username: 用户名（全局唯一）
            password: 密码
            phone: 手机号（可选，全局唯一）
        """
        auth_config = await self._app_config_service.get_auth_config()
        if not auth_config.registration_enabled or not auth_config.email_registration_enabled:
            raise BadRequestError("Email registration is disabled")
        normalized = address.strip().casefold()
        if not _EMAIL_RE.fullmatch(normalized):
            raise BadRequestError("The verification code is invalid or expired")
        # 验证码摘要绑定挑战 ID，防止跨挑战重放
        verified = await self._challenge_store.verify(
            challenge_id,
            self._digest("registration", challenge_id, normalized, verification_code),
        )
        if not verified:
            raise BadRequestError("The verification code is invalid or expired")

        async with self._uow_factory() as uow:
            if await uow.user_contact.get_by_value("email", normalized):
                raise ConflictError("Unable to create account with the supplied details")
            normalized_username = username.strip()
            normalized_phone = phone.strip()
            if not normalized_username:
                raise BadRequestError("A username is required")
            if await uow.user.get_by_username(normalized_username):
                raise ConflictError("Unable to create account with the supplied details")
            if normalized_phone and await uow.user.get_by_phone(normalized_phone):
                raise ConflictError("Unable to create account with the supplied details")
            user = User(
                username=normalized_username,
                phone=normalized_phone,
                email=normalized,
                hashed_password=hash_password(password),
                role=UserRole.USER,
                is_active=True,
            )
            await uow.user.save(user)
            await uow.user_contact.save(UserContact(
                user_id=user.id,
                channel="email",
                normalized_value=normalized,
                verified_at=datetime.now(timezone.utc),
            ))
        if self._subscription_grant_service is not None:
            try:
                await self._subscription_grant_service.grant_signup(user.id)
            except Exception as exc:  # 赠送失败不阻断注册
                logger.warning(
                    "signup credit grant failed (non-blocking): user=%s err=%s", user.id, exc,
                )
        return user, *create_token_pair(user.id, user.auth_version)

    async def email_login(self, email: str, password: str) -> Tuple[User, str, str]:
        """通过已验证的归一化邮箱地址认证用户"""
        auth_config = await self._app_config_service.get_auth_config()
        if not auth_config.email_login_enabled:
            raise BadRequestError("Email sign-in is disabled")
        normalized = email.strip().casefold()
        async with self._uow_factory() as uow:
            contact = await uow.user_contact.get_by_value("email", normalized)
            user = await uow.user.get_by_id(contact.user_id) if contact else None
        if not user or not contact or not user.hashed_password or not verify_password(password, user.hashed_password):
            raise BadRequestError("Incorrect email address or password")
        if not user.is_active:
            raise BadRequestError("The user has been disabled, please contact an administrator")
        return user, *create_token_pair(user.id, user.auth_version)

    def _digest(self, purpose: str, challenge_id: str, address: str, code: str) -> str:
        """生成绑定用途的 HMAC 摘要，避免验证码跨流程复用"""
        return hmac.new(
            self._digest_secret,
            f"{purpose}:{challenge_id}:{address}:{code}".encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
