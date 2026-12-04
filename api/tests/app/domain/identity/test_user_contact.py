"""Tests for verified contact domain and persistence mapping."""
from datetime import datetime

from sqlalchemy import UniqueConstraint

from app.domain.identity.models.user_contact import UserContact
from app.infrastructure.persistence.identity.models.user_contact import UserContactModel


def test_user_contact_round_trips_through_orm():
    verified_at = datetime(2026, 12, 4, 10, 30)
    contact = UserContact(
        id="contact-1",
        user_id="user-1",
        channel="phone",
        normalized_value="+886912345678",
        region="TW",
        verified_at=verified_at,
    )

    mapped = UserContactModel.from_domain(contact)
    restored = mapped.to_domain()

    assert restored == contact


def test_user_contact_database_constraints_prevent_duplicate_ownership():
    constraints = {
        tuple(constraint.columns.keys())
        for constraint in UserContactModel.__table__.constraints
        if isinstance(constraint, UniqueConstraint)
    }

    assert ("channel", "normalized_value") in constraints
    assert ("user_id", "channel") in constraints
