"""Email registration and verified-contact login application service."""
import hashlib
import hmac
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Callable

from app.application.admin.settings.email_service import EmailConfigurationService
from app.application.app_config.service import AppConfigService
from app.application.errors.exceptions import BadRequestError, ConflictError, TooManyRequestsError
from app.core.security import create_token_pair, hash_password, verify_password
from app.domain.identity.models.user import User, UserRole
from app.domain.identity.models.user_contact import UserContact
from app.domain.ports.notifications.challenges import VerificationChallenge, VerificationChallengeStore
from app.domain.ports.storage.uow import IUnitOfWork

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_CODE_TTL_SECONDS = 600
_RESEND_SECONDS = 60


class RegistrationService:
    """Coordinate registration policy, email challenges, users, and contacts."""

    def __init__(
        self,
        uow_factory: Callable[[], IUnitOfWork],
        app_config_service: AppConfigService,
        email_config_service: EmailConfigurationService,
        challenge_store: VerificationChallengeStore,
        digest_secret: bytes,
    ) -> None:
        self._uow_factory = uow_factory
        self._app_config_service = app_config_service
        self._email_config_service = email_config_service
        self._challenge_store = challenge_store
        self._digest_secret = digest_secret

    async def request_challenge(self, channel: str, address: str, region: str | None = None) -> dict:
        """Send a registration code while keeping existing-address results generic."""
        auth_config = await self._app_config_service.get_auth_config()
        if not auth_config.registration_enabled:
            raise BadRequestError("Registration is disabled")
        if channel != "email" or not auth_config.email_registration_enabled:
            raise BadRequestError("This registration channel is unavailable")
        smtp_status = await self._email_config_service.get_config()
        if not smtp_status.get("has_password"):
            raise BadRequestError("Email registration is unavailable until SMTP is configured")
        normalized = address.strip().casefold()
        if not _EMAIL_RE.fullmatch(normalized):
            raise BadRequestError("Enter a valid email address")

        challenge_id = secrets.token_urlsafe(24)
        code = f"{secrets.randbelow(1_000_000):06d}"
        challenge = VerificationChallenge(
            id=challenge_id,
            channel="email",
            destination=normalized,
            purpose="registration",
            code_digest=self._digest(challenge_id, normalized, code),
            expires_at=datetime.now(timezone.utc) + timedelta(seconds=_CODE_TTL_SECONDS),
        )
        if not await self._challenge_store.create(challenge, _RESEND_SECONDS):
            raise TooManyRequestsError("Please wait before requesting another verification code")

        async with self._uow_factory() as uow:
            existing = await uow.user_contact.get_by_value("email", normalized)
        if not existing:
            sender = await self._email_config_service.get_sender()
            await sender.send(
                normalized,
                "Your registration verification code",
                f"Your verification code is {code}. It expires in 10 minutes.",
            )
        return {
            "challenge_id": challenge_id,
            "expires_in": _CODE_TTL_SECONDS,
            "resend_after": _RESEND_SECONDS,
        }

    async def register(
        self, challenge_id: str, address: str, verification_code: str, username: str, password: str,
    ):
        """Verify an email challenge and create a regular user and verified contact."""
        auth_config = await self._app_config_service.get_auth_config()
        if not auth_config.registration_enabled or not auth_config.email_registration_enabled:
            raise BadRequestError("Email registration is disabled")
        normalized = address.strip().casefold()
        if not _EMAIL_RE.fullmatch(normalized):
            raise BadRequestError("The verification code is invalid or expired")
        # Challenge values are digested with the challenge id to prevent cross-challenge replay.
        verified = await self._challenge_store.verify(
            challenge_id,
            self._digest(challenge_id, normalized, verification_code),
        )
        if not verified:
            raise BadRequestError("The verification code is invalid or expired")

        async with self._uow_factory() as uow:
            if await uow.user_contact.get_by_value("email", normalized):
                raise ConflictError("Unable to create account with the supplied details")
            if await uow.user.get_by_username(username):
                raise ConflictError("Unable to create account with the supplied details")
            user = User(
                username=username,
                phone="",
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
        return user, *create_token_pair(user.id)

    async def email_login(self, email: str, password: str):
        """Authenticate a user by a verified normalized email address."""
        auth_config = await self._app_config_service.get_auth_config()
        if not auth_config.password_enabled:
            raise BadRequestError("Password sign-in is disabled")
        normalized = email.strip().casefold()
        async with self._uow_factory() as uow:
            contact = await uow.user_contact.get_by_value("email", normalized)
            user = await uow.user.get_by_id(contact.user_id) if contact else None
        if not user or not contact or not user.hashed_password or not verify_password(password, user.hashed_password):
            raise BadRequestError("Incorrect email address or password")
        if not user.is_active:
            raise BadRequestError("The user has been disabled, please contact an administrator")
        return user, *create_token_pair(user.id)

    def _digest(self, challenge_id: str, address: str, code: str) -> str:
        return hmac.new(
            self._digest_secret,
            f"{challenge_id}:{address}:{code}".encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
