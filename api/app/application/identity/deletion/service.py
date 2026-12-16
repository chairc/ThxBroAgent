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

"""Self-service account deletion, freeze, recovery and administrative review."""
import logging
from datetime import datetime, timedelta
from typing import Awaitable, Callable, Dict, List, Optional

from app.application.admin.services.asset_admin_service import AssetAdminService
from app.application.errors.exceptions import (
    BadRequestError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
)
from app.application.identity.registration.service import ACCOUNT_DELETION_PURPOSE, RegistrationService
from app.core.security import verify_password
from app.domain.identity.models.user import User, UserRole
from app.domain.ports.storage.uow import IUnitOfWork

logger = logging.getLogger(__name__)

_GRACE_PERIOD_DAYS = 30
_MSG_VERIFICATION_FAILED = "Unable to verify the account details"
_MSG_NO_PENDING = "This account has no pending deletion request"
_MSG_EXPIRED = "The recovery period has ended and the account is being removed"
_MSG_SUPER_ADMIN = "Super administrators cannot delete their own account"


class AccountDeletionService:
    """Coordinate identity re-verification, asset disposition, freeze and recovery."""

    def __init__(
        self,
        uow_factory: Callable[[], IUnitOfWork],
        registration_service: RegistrationService,
        asset_service: AssetAdminService,
        automation_pauser: Optional[Callable[[str], Awaitable[List[str]]]] = None,
        automation_resumer: Optional[Callable[[str, List[str]], Awaitable[None]]] = None,
    ) -> None:
        self._uow_factory = uow_factory
        self._registration_service = registration_service
        self._assets = asset_service
        self._automation_pauser = automation_pauser
        self._automation_resumer = automation_resumer

    async def preview(self, user_id: str) -> Dict:
        """Return identity state, verification options and asset disposition.

        Args:
            user_id: Authenticated user ID
        """
        async with self._uow_factory() as uow:
            user = await uow.user.get_by_id(user_id)
            if not user:
                raise NotFoundError("User not found")
            impact = await self._assets.collect_asset_impact(uow, user_id)
            contacts = await uow.user_contact.list_for_user(user_id)
            identities = await uow.user_identity.list_by_user(user_id)
        methods = []
        if user.hashed_password:
            methods.append("password")
        if any(c.channel == "email" and c.verified_at for c in contacts):
            methods.append("email")
        return {
            "user_id": user.id,
            "username": user.username,
            "display_name": user.display_name,
            "role": user.role.value,
            "is_pending_deletion": bool(user.deletion_due_at),
            "deletion_requested_at": user.deletion_requested_at,
            "deletion_due_at": user.deletion_due_at,
            "grace_days": _GRACE_PERIOD_DAYS,
            "verification_methods": methods,
            "has_third_party_identity": bool(identities),
            "assets": impact,
        }

    async def request_challenge(self, user_id: str) -> Dict:
        """Send a deletion confirmation code to the user's verified email.

        Args:
            user_id: Authenticated user ID
        """
        async with self._uow_factory() as uow:
            user = await uow.user.get_by_id(user_id)
            if not user:
                raise NotFoundError("User not found")
            email = await self._verified_email(uow, user_id)
        if not email:
            raise BadRequestError("No verified email address is available for confirmation")
        return await self._registration_service.send_verification_code(
            email, ACCOUNT_DELETION_PURPOSE,
        )

    async def request_deletion(
        self,
        user_id: str,
        verification_type: str,
        password: Optional[str] = None,
        challenge_id: Optional[str] = None,
        verification_code: Optional[str] = None,
    ) -> Dict:
        """Verify identity, dispose owned assets and freeze the account.

        Args:
            user_id: Authenticated user ID
            verification_type: password or email
            password: Current password when verification_type=password
            challenge_id: Email challenge identifier
            verification_code: One-time email code
        """
        now = datetime.now()
        # 先做一次无锁再验证，避免密码错误时误停用户自动化
        async with self._uow_factory() as uow:
            current = await uow.user.get_by_id(user_id)
            if not current:
                raise NotFoundError("User not found")
            if current.role is UserRole.SUPER_ADMIN:
                raise ForbiddenError(_MSG_SUPER_ADMIN)
            if current.deletion_due_at:
                raise ConflictError("A deletion request is already pending for this account")
            verified_email = await self._verify_identity(
                uow, current, verification_type, password, challenge_id, verification_code,
            )

        paused_tasks: List[str] = []
        if self._automation_pauser:
            paused_tasks = await self._automation_pauser(user_id)

        try:
            async with self._uow_factory() as uow:
                user = await uow.user.get_by_id_for_update(user_id)
                if not user:
                    raise NotFoundError("User not found")
                if user.role is UserRole.SUPER_ADMIN:
                    raise ForbiddenError(_MSG_SUPER_ADMIN)
                if user.deletion_due_at:
                    raise ConflictError("A deletion request is already pending for this account")
                if verified_email is not None:
                    # 挑战已消费，锁内重新确认它仍绑定当前账号的已验证地址。
                    if await self._verified_email(uow, user.id) != verified_email:
                        raise BadRequestError(_MSG_VERIFICATION_FAILED)
                else:
                    await self._verify_identity(
                        uow, user, verification_type, password, challenge_id, verification_code,
                    )
                operator = await self._asset_receiver(uow, user.id)
                await self._assets.dispose_owned_assets(
                    uow, user, operator, archive_assets=True,
                    force_public=True, revoke_inbound=True,
                )
                await uow.account_cleanup.cancel_pending_messages(user.id)
                user.deletion_original_active = user.is_active
                user.is_active = False
                user.deletion_requested_at = now
                user.deletion_due_at = now + timedelta(days=_GRACE_PERIOD_DAYS)
                user.deletion_cleanup_claimed_at = None
                user.deletion_cleanup_attempts = 0
                user.auth_version += 1
                await uow.user.save(user)
        except Exception:
            # 冻结事务失败时还原已暂停的自动化，避免账户状态与任务状态不一致
            if paused_tasks and self._automation_resumer:
                try:
                    await self._automation_resumer(user_id, paused_tasks)
                except Exception as resume_error:
                    logger.warning("automation resume after failed deletion failed: %s", resume_error)
            raise

        logger.info("account deletion accepted: user=%s", user.id)
        return {
            "accepted": True,
            "deletion_requested_at": user.deletion_requested_at,
            "deletion_due_at": user.deletion_due_at,
        }

    async def request_recovery_challenge(self, email: str) -> Dict:
        """Send a recovery code when the address belongs to a pending deletion.

        The response shape is identical for unknown or non-pending addresses to
        avoid account enumeration.

        Args:
            email: Address supplied by the user
        """
        normalized = (email or "").strip().casefold()
        async with self._uow_factory() as uow:
            contact = await uow.user_contact.get_by_value("email", normalized)
            user = await uow.user.get_by_id(contact.user_id) if contact else None
        if contact and contact.verified_at and user and user.deletion_due_at:
            return await self._registration_service.send_verification_code(
                normalized, ACCOUNT_DELETION_PURPOSE,
            )
        return {
            "challenge_id": "invalid",
            "expires_in": 600,
            "resend_after": 60,
        }

    async def cancel_deletion(
        self,
        identifier: str,
        verification_type: str,
        password: Optional[str] = None,
        challenge_id: Optional[str] = None,
        verification_code: Optional[str] = None,
    ) -> Dict:
        """Verify identity and cancel a pending deletion during the grace period.

        Args:
            identifier: Verified email address or username
            verification_type: password or email
            password: Current password when verification_type=password
            challenge_id: Email challenge identifier
            verification_code: One-time email code
        """
        async with self._uow_factory() as uow:
            user = await self._resolve_account(uow, identifier)
            if not user:
                raise BadRequestError(_MSG_VERIFICATION_FAILED)
            user = await uow.user.get_by_id_for_update(user.id)
            if not user or not user.deletion_due_at:
                raise BadRequestError(_MSG_NO_PENDING)

            await self._verify_identity(
                uow, user, verification_type, password, challenge_id, verification_code,
            )
            if user.deletion_due_at <= datetime.now():
                raise ForbiddenError(_MSG_EXPIRED)

            user.is_active = (
                True if user.deletion_original_active is None
                else bool(user.deletion_original_active)
            )
            user.deletion_requested_at = None
            user.deletion_due_at = None
            user.deletion_original_active = None
            user.deletion_cleanup_claimed_at = None
            user.deletion_cleanup_attempts = 0
            user.auth_version += 1
            await uow.user.save(user)

        logger.info("account deletion cancelled by owner: user=%s", user.id)
        return {"cancelled": True}

    async def list_pending(self) -> list[Dict]:
        """List accounts awaiting permanent cleanup without exposing full PII."""
        async with self._uow_factory() as uow:
            users = await uow.user.list_pending_deletion()
        return [
            {
                "user_id": u.id,
                "username_masked": _mask(u.username),
                "display_name_masked": _mask(u.display_name or ""),
                "deletion_requested_at": u.deletion_requested_at,
                "deletion_due_at": u.deletion_due_at,
                "cleanup_attempts": u.deletion_cleanup_attempts,
            }
            for u in users
        ]

    async def admin_cancel(self, user_id: str, operator_id: str) -> Dict:
        """Cancel a pending deletion as a super administrator.

        Args:
            user_id: Target account
            operator_id: Acting super administrator
        """
        async with self._uow_factory() as uow:
            user = await uow.user.get_by_id_for_update(user_id)
            if not user:
                raise NotFoundError("User not found")
            if not user.deletion_due_at:
                raise BadRequestError(_MSG_NO_PENDING)
            user.is_active = (
                True if user.deletion_original_active is None
                else bool(user.deletion_original_active)
            )
            user.deletion_requested_at = None
            user.deletion_due_at = None
            user.deletion_original_active = None
            user.deletion_cleanup_claimed_at = None
            user.deletion_cleanup_attempts = 0
            user.auth_version += 1
            await uow.user.save(user)

        logger.info(
            "admin_audit action=cancel_account_deletion operator=%s", operator_id,
        )
        return {"cancelled": True}

    # ==================== 内部实现 ====================

    async def _verify_identity(
        self,
        uow: IUnitOfWork,
        user: User,
        verification_type: str,
        password: Optional[str],
        challenge_id: Optional[str],
        verification_code: Optional[str],
    ) -> Optional[str]:
        """验证当前凭证，邮箱方式返回已核验的地址供锁内复核"""
        if verification_type == "password":
            if not user.hashed_password or not password or not verify_password(password, user.hashed_password):
                raise BadRequestError(_MSG_VERIFICATION_FAILED)
            return None
        if verification_type != "email":
            raise BadRequestError("Unsupported verification method")
        email = await self._verified_email(uow, user.id)
        if not email or not challenge_id or not verification_code:
            raise BadRequestError(_MSG_VERIFICATION_FAILED)
        normalized = await self._registration_service.verify_verification_code(
            challenge_id, email, verification_code, ACCOUNT_DELETION_PURPOSE,
        )
        if not normalized or normalized != email:
            raise BadRequestError(_MSG_VERIFICATION_FAILED)
        return normalized

    @staticmethod
    async def _verified_email(uow: IUnitOfWork, user_id: str) -> Optional[str]:
        """Return the user's verified email address, if any."""
        contacts = await uow.user_contact.list_for_user(user_id)
        return next(
            (c.normalized_value for c in contacts if c.channel == "email" and c.verified_at),
            None,
        )

    @staticmethod
    async def _resolve_account(uow: IUnitOfWork, identifier: str) -> Optional[User]:
        """Resolve a pending account by verified email or username."""
        value = (identifier or "").strip()
        if "@" in value:
            contact = await uow.user_contact.get_by_value("email", value.casefold())
            return await uow.user.get_by_id(contact.user_id) if contact else None
        return await uow.user.get_by_username(value)

    @staticmethod
    async def _asset_receiver(uow: IUnitOfWork, exclude_user_id: str) -> str:
        """Pick an active super administrator to receive archived assets."""
        admins = await uow.user.list_by_role(UserRole.SUPER_ADMIN.value, active_only=True)
        receiver = next((a for a in admins if a.id != exclude_user_id), None)
        if not receiver:
            raise ConflictError(
                "No active super administrator is available to receive the account assets",
            )
        return receiver.id


def _mask(value: str) -> str:
    """Mask an identifier, keeping only its first character."""
    text = value or ""
    if not text:
        return ""
    return f"{text[0]}***"
