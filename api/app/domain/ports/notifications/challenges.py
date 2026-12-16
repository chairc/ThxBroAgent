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
