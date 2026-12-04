"""Account cleanup persistence port.

Coordinates atomic claiming of due accounts and permanent removal of all
personal rows. Implementations own the concrete table order so application
services do not depend on persistence details.
"""
from datetime import datetime
from typing import List, Optional, Protocol, Tuple


class AccountCleanupRepository(Protocol):
    """Persist cleanup leases and purge personal data."""

    async def claim_due_user(
        self, now: datetime, lease_seconds: int, max_attempts: int,
    ) -> Optional[str]:
        """Atomically lease one account whose grace period has ended.

        Args:
            now: Current time
            lease_seconds: Claim validity duration
            max_attempts: Accounts at or above this attempt count are skipped

        Returns:
            User ID when a claim succeeds; None when nothing is due
        """
        ...

    async def collect_file_assets(self, user_id: str) -> List[Tuple[str, str]]:
        """Collect (file_id, object_key) pairs referenced by the user's sessions.

        Args:
            user_id: User ID
        """
        ...

    async def purge_user(self, user_id: str, file_ids: List[str]) -> None:
        """Delete personal rows for the user in dependency order.

        Args:
            user_id: User ID
            file_ids: File metadata rows to delete after object removal
        """
        ...

    async def release_claim(self, user_id: str) -> None:
        """Release the lease so another worker can retry later.

        Args:
            user_id: User ID
        """
        ...

    async def cancel_pending_messages(self, user_id: str) -> int:
        """Cancel queued/claimed messages so a frozen account cannot start new runs.

        Args:
            user_id: User ID

        Returns:
            Number of cancelled queue rows
        """
        ...
