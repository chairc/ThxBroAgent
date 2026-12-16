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

"""Tests for atomic Redis verification challenge behavior."""
from datetime import datetime, timedelta, timezone

import fakeredis.aioredis
import pytest

from app.domain.ports.notifications.challenges import VerificationChallenge
from app.infrastructure.storage.redis_challenge_store import RedisChallengeStore


def _challenge(challenge_id: str, destination: str = "user@example.com") -> VerificationChallenge:
    return VerificationChallenge(
        id=challenge_id,
        channel="email",
        destination=destination,
        purpose="registration",
        code_digest="digest-123",
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=5),
        max_attempts=2,
    )


@pytest.mark.asyncio
async def test_challenge_cooldown_attempt_limit_and_single_use():
    client = fakeredis.aioredis.FakeRedis(decode_responses=True)
    store = RedisChallengeStore(client, b"test-secret")
    challenge = _challenge("challenge-1")

    assert await store.create(challenge, cooldown_seconds=60) is True
    assert await store.create(_challenge("challenge-2"), cooldown_seconds=60) is False
    assert await store.verify(challenge.id, "wrong") is False
    assert await store.verify(challenge.id, "digest-123") is True
    assert await store.verify(challenge.id, "digest-123") is False

    await client.aclose()


@pytest.mark.asyncio
async def test_challenge_expires_and_contact_is_not_in_redis_keys():
    client = fakeredis.aioredis.FakeRedis(decode_responses=True)
    store = RedisChallengeStore(client, b"test-secret")
    challenge = _challenge("challenge-3")
    await store.create(challenge, cooldown_seconds=60)

    keys = [key async for key in client.scan_iter()]
    assert not any(challenge.destination in key for key in keys)
    await client.delete(f"auth:challenge:value:{challenge.id}")
    assert await store.verify(challenge.id, "digest-123") is False

    await client.aclose()
