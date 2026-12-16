#!/usr/bin/env python
# -*- coding: utf-8 -*-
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
