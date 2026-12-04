"""Domain contracts for short-lived verification challenges."""
from datetime import datetime
from typing import Literal, Protocol

from pydantic import BaseModel


class VerificationChallenge(BaseModel):
    """A one-time challenge bound to a channel, destination, and purpose."""

    id: str
    channel: Literal["phone", "email"]
    destination: str
    purpose: Literal["registration", "third_party_registration", "account_recovery", "account_deletion"]
    code_digest: str
    expires_at: datetime
    max_attempts: int = 5


class VerificationChallengeStore(Protocol):
    """Store and consume one-time challenges without exposing raw codes."""

    async def create(self, challenge: VerificationChallenge, cooldown_seconds: int) -> bool:
        """Create a challenge unless the destination is in its resend cooldown."""
        ...

    async def verify(self, challenge_id: str, code_digest: str) -> bool:
        """Atomically verify and consume a challenge, counting wrong attempts."""
        ...
