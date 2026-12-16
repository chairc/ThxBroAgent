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

"""SMTP email sender with bounded network timeouts and normalized errors."""
import asyncio
import logging
import smtplib
from email.message import EmailMessage

from app.domain.ports.notifications.delivery import EmailDeliveryConfig, NotificationDeliveryError

logger = logging.getLogger(__name__)


class SMTPEmailSender:
    """Deliver plain-text messages through a configured SMTP server."""

    def __init__(self, config: EmailDeliveryConfig) -> None:
        self._config = config

    async def send(self, recipient: str, subject: str, text: str) -> None:
        """Send a message in a worker thread so SMTP IO does not block the event loop."""
        try:
            await asyncio.wait_for(
                asyncio.to_thread(self._send_sync, recipient, subject, text),
                timeout=self._config.timeout_seconds + 1,
            )
        except Exception as exc:
            # Do not log the recipient, SMTP response, or credentials.
            logger.warning("SMTP delivery failed (%s)", type(exc).__name__)
            raise NotificationDeliveryError("Email delivery is unavailable") from None

    def _send_sync(self, recipient: str, subject: str, text: str) -> None:
        message = EmailMessage()
        message["From"] = self._config.sender
        message["To"] = recipient
        message["Subject"] = subject
        message.set_content(text)
        smtp_type = smtplib.SMTP_SSL if self._config.use_ssl else smtplib.SMTP
        with smtp_type(
            self._config.host,
            self._config.port,
            timeout=self._config.timeout_seconds,
        ) as client:
            if self._config.use_starttls and not self._config.use_ssl:
                client.starttls()
            client.login(self._config.username, self._config.password)
            client.send_message(message)
