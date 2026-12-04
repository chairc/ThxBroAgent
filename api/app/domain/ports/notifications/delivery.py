"""Domain contracts for outgoing verification messages."""
from typing import Protocol


class NotificationDeliveryError(RuntimeError):
    """Normalized delivery failure that does not contain provider details."""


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
