"""Domain contracts for outgoing verification messages."""
from dataclasses import dataclass
from typing import Protocol


class NotificationDeliveryError(RuntimeError):
    """Normalized delivery failure that does not contain provider details."""


@dataclass(frozen=True)
class EmailDeliveryConfig:
    """SMTP connection settings required by an email adapter."""

    host: str
    port: int
    username: str
    password: str
    sender: str
    use_ssl: bool = False
    use_starttls: bool = True
    timeout_seconds: float = 10


class EmailSender(Protocol):
    """Send an email without exposing provider-specific details to application code."""

    async def send(self, recipient: str, subject: str, text: str) -> None:
        """Send a plain-text email."""
        ...


class SmsSender(Protocol):
    """Send an SMS using a configured provider adapter."""

    async def send(self, recipient: str, text: str) -> None:
        """Send a plain-text SMS."""
        ...
