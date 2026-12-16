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

"""Account deletion route contract tests (direct route-function invocation)."""
from datetime import datetime, timedelta

import pytest

from app.application.admin.models import AdminAssetImpactResponse
from app.interfaces.http.identity.account_deletion_routes import (
    cancel_account_deletion,
    get_account_deletion_impact,
    request_account_deletion,
    request_account_recovery_challenge,
)
from app.interfaces.schemas.identity.account_deletion import (
    AccountDeletionCancelRequest,
    AccountDeletionRecoveryChallengeRequest,
    AccountDeletionVerifyRequest,
)


class FakeAccountDeletionService:
    def __init__(self) -> None:
        self.now = datetime(2026, 12, 4, 12, 0, 0)

    async def preview(self, user_id):
        return {
            "user_id": user_id,
            "username": "alice",
            "display_name": "Alice",
            "role": "user",
            "is_pending_deletion": False,
            "deletion_requested_at": None,
            "deletion_due_at": None,
            "grace_days": 30,
            "verification_methods": ["password", "email"],
            "has_third_party_identity": True,
            "assets": AdminAssetImpactResponse(user_id=user_id, exists=True),
        }

    async def request_deletion(self, user_id, verification_type, password, challenge_id, code):
        return {
            "accepted": True,
            "deletion_requested_at": self.now,
            "deletion_due_at": self.now + timedelta(days=30),
        }

    async def request_recovery_challenge(self, email):
        return {"challenge_id": "challenge-1", "expires_in": 600, "resend_after": 60}

    async def cancel_deletion(self, identifier, verification_type, password, challenge_id, code):
        return {"cancelled": True}


@pytest.mark.asyncio
async def test_impact_route_returns_asset_disposition_and_methods():
    response = await get_account_deletion_impact(
        current_user_id="user-1", service=FakeAccountDeletionService(),
    )

    assert response.data.user_id == "user-1"
    assert response.data.grace_days == 30
    assert response.data.verification_methods == ["password", "email"]
    assert response.data.assets.exists is True


@pytest.mark.asyncio
async def test_request_and_cancel_routes_map_contract():
    service = FakeAccountDeletionService()
    accepted = await request_account_deletion(
        request=AccountDeletionVerifyRequest(
            verification_type="password", password="correct horse battery",
        ),
        current_user_id="user-1",
        service=service,
    )
    assert accepted.data.accepted is True
    assert accepted.data.deletion_due_at - accepted.data.deletion_requested_at == timedelta(days=30)

    recovery = await request_account_recovery_challenge(
        request=AccountDeletionRecoveryChallengeRequest(email="alice@example.com"),
        service=service,
    )
    assert recovery.data.challenge_id == "challenge-1"

    cancelled = await cancel_account_deletion(
        request=AccountDeletionCancelRequest(
            identifier="alice@example.com",
            verification_type="email",
            challenge_id="challenge-1",
            verification_code="123456",
        ),
        service=service,
    )
    assert cancelled.data.cancelled is True
