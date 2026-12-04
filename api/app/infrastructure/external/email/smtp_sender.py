"""SMTP email sender with bounded network timeouts and normalized errors."""
import asyncio
import logging
import smtplib
from dataclasses import dataclass
from email.message import EmailMessage

from app.domain.ports.notifications.delivery import NotificationDeliveryError

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class SMTPConfig:
    """SMTP connection details supplied by the protected configuration service."""

    host: str
    port: int
    username: str
    password: str
    sender: str
    use_ssl: bool = False
    use_starttls: bool = True
    timeout_seconds: float = 10


class SMTPEmailSender:
    """Deliver plain-text messages through a configured SMTP server."""

    def __init__(self, config: SMTPConfig) -> None:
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
