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

"""Redis-backed atomic one-time verification challenge storage."""
import hashlib
import hmac
from datetime import datetime, timezone

from redis.asyncio import Redis

from app.domain.ports.notifications.challenges import VerificationChallenge


_CREATE_SCRIPT = """
if redis.call('SET', KEYS[2], '1', 'EX', ARGV[2], 'NX') == false then
    return 0
end
redis.call('SET', KEYS[1], ARGV[1], 'EX', ARGV[3])
redis.call('SET', KEYS[3], '0', 'EX', ARGV[3])
redis.call('SET', KEYS[4], ARGV[4], 'EX', ARGV[3])
return 1
"""

_VERIFY_SCRIPT = """
local expected = redis.call('GET', KEYS[1])
if not expected then return -1 end
local attempts = redis.call('INCR', KEYS[2])
local max_attempts = tonumber(redis.call('GET', KEYS[3]) or '5')
if attempts > max_attempts then
    redis.call('DEL', KEYS[1], KEYS[2], KEYS[3])
    return -2
end
if expected ~= ARGV[1] then return 0 end
redis.call('DEL', KEYS[1], KEYS[2], KEYS[3])
return 1
"""


class RedisChallengeStore:
    """Persist verification digests and enforce cooldown/attempt rules atomically."""

    def __init__(self, client: Redis, address_key_secret: bytes) -> None:
        self._client = client
        self._address_key_secret = address_key_secret

    def _destination_key(self, challenge: VerificationChallenge) -> str:
        """Hash contact identifiers so Redis keys contain no email or phone number."""
        digest = hmac.new(
            self._address_key_secret,
            f"{challenge.channel}:{challenge.purpose}:{challenge.destination}".encode(),
            hashlib.sha256,
        ).hexdigest()
        return f"auth:challenge:cooldown:{digest}"

    async def create(self, challenge: VerificationChallenge, cooldown_seconds: int) -> bool:
        """Create a challenge and its resend cooldown in a single Redis script."""
        now = datetime.now(timezone.utc)
        ttl = max(1, int((challenge.expires_at - now).total_seconds()))
        result = await self._client.eval(
            _CREATE_SCRIPT,
            4,
            f"auth:challenge:value:{challenge.id}",
            self._destination_key(challenge),
            f"auth:challenge:attempts:{challenge.id}",
            f"auth:challenge:max-attempts:{challenge.id}",
            challenge.code_digest,
            max(1, cooldown_seconds),
            ttl,
            challenge.max_attempts,
        )
        return result == 1

    async def verify(self, challenge_id: str, code_digest: str) -> bool:
        """Consume valid challenges once and delete them after too many failures."""
        # The caller supplies only a digest; raw verification codes never reach Redis.
        result = await self._client.eval(
            _VERIFY_SCRIPT,
            3,
            f"auth:challenge:value:{challenge_id}",
            f"auth:challenge:attempts:{challenge_id}",
            f"auth:challenge:max-attempts:{challenge_id}",
            code_digest,
        )
        return result == 1
