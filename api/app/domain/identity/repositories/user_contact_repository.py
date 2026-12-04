#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Verified user contact repository port."""
from typing import List, Optional, Protocol

from app.domain.identity.models.user_contact import UserContact


class UserContactRepository(Protocol):
    """Persistence contract for verified user contacts."""

    async def save(self, contact: UserContact) -> None:
        """Persist a contact, relying on database uniqueness constraints."""
        ...

    async def get_by_value(self, channel: str, normalized_value: str) -> Optional[UserContact]:
        """Find the owner of a normalized, verified contact."""
        ...

    async def list_for_user(self, user_id: str) -> List[UserContact]:
        """List verified contacts for a user."""
        ...

    async def delete_by_user_and_channel(self, user_id: str, channel: str) -> None:
        """Delete a user's verified contact on one channel, if present."""
        ...

    async def delete_for_user(self, user_id: str) -> None:
        """Delete all verified contacts for a user."""
        ...
