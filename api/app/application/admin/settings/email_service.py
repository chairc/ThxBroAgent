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

"""Protected SMTP configuration and test-message application service."""
from typing import Any, Callable

from app.application.errors.exceptions import BadRequestError, ForbiddenError
from app.domain.ports.notifications.delivery import EmailDeliveryConfig, EmailSender
from app.domain.ports.security.secret_cipher import SecretCipher
from app.domain.ports.storage.uow import IUnitOfWork

_SETTING_KEY = "auth.smtp"


class EmailConfigurationService:
    """Read and update encrypted SMTP settings and send safe test messages."""

    def __init__(
        self,
        uow_factory: Callable[[], IUnitOfWork],
        cipher: SecretCipher,
        sender_factory: Callable[[EmailDeliveryConfig], EmailSender],
    ) -> None:
        self._uow_factory = uow_factory
        self._cipher = cipher
        self._sender_factory = sender_factory

    async def get_config(self) -> dict[str, Any]:
        """Return SMTP settings without the password or encrypted value."""
        settings = await self._get_stored_settings()
        return self._public_view(settings)

    async def get_sender(self):
        """Return a configured email sender for application workflows."""
        return self._sender_factory(await self._load_smtp_config())

    async def update_config(self, values: dict[str, Any], updated_by: str) -> dict[str, Any]:
        """Persist settings while retaining a previously saved password when omitted."""
        current = await self._get_stored_settings()
        password = str(values.pop("password", "") or "")
        if password:
            values["password"] = self._cipher.encrypt(password)
        else:
            previous_password = current.get("password", "")
            values["password"] = (
                self._cipher.encrypt(previous_password) if previous_password else ""
            )
        await self._validate_ready(values)
        async with self._uow_factory() as uow:
            await uow.system_setting.upsert_many({_SETTING_KEY: values}, updated_by)
        return self._public_view(values)

    async def send_test(self, super_admin_id: str) -> None:
        """Send a test message only to the current super-admin's verified email."""
        async with self._uow_factory() as uow:
            user = await uow.user.get_by_id(super_admin_id)
            contacts = await uow.user_contact.list_for_user(super_admin_id)
        if not user or user.role.value != "super_admin":
            raise ForbiddenError("A super administrator is required")
        verified_email = next(
            (contact.normalized_value for contact in contacts
             if contact.channel == "email" and contact.verified_at),
            None,
        )
        if not verified_email:
            raise BadRequestError("The current super administrator has no verified email address")
        config = await self._load_smtp_config()
        await self._sender_factory(config).send(
            verified_email,
            "Email configuration test",
            "This message confirms that the configured email service can deliver messages.",
        )

    async def _get_stored_settings(self) -> dict[str, Any]:
        async with self._uow_factory() as uow:
            all_settings = await uow.system_setting.get_all()
        raw = all_settings.get(_SETTING_KEY, {})
        if not isinstance(raw, dict):
            return {}
        values = dict(raw)
        if values.get("password"):
            values["password"] = self._cipher.decrypt(values["password"])
        return values

    async def _load_smtp_config(self) -> EmailDeliveryConfig:
        values = await self._get_stored_settings()
        await self._validate_ready(values)
        return EmailDeliveryConfig(**values)

    @staticmethod
    async def _validate_ready(values: dict[str, Any]) -> None:
        if not values.get("host") or not values.get("username") or not values.get("sender"):
            raise BadRequestError("SMTP host, username, and sender are required")
        if not values.get("password"):
            raise BadRequestError("SMTP password is not configured")

    @staticmethod
    def _public_view(values: dict[str, Any]) -> dict[str, Any]:
        return {
            "host": values.get("host", ""),
            "port": values.get("port", 587),
            "username": values.get("username", ""),
            "sender": values.get("sender", ""),
            "use_ssl": values.get("use_ssl", False),
            "use_starttls": values.get("use_starttls", True),
            "has_password": bool(values.get("password")),
        }
