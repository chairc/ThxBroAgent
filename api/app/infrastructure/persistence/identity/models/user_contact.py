#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Verified user contact ORM model."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.persistence.base import Base

if TYPE_CHECKING:
    from app.domain.identity.models.user_contact import UserContact


class UserContactModel(Base):
    """Normalized and verified contact ownership record."""

    __tablename__ = "user_contacts"
    __table_args__ = (
        UniqueConstraint("channel", "normalized_value", name="uq_user_contacts_channel_value"),
        UniqueConstraint("user_id", "channel", name="uq_user_contacts_user_channel"),
        {"comment": "用户已验证联系方式"},
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, nullable=False,
                                    default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(
        String(255), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True,
    )
    channel: Mapped[str] = mapped_column(String(16), nullable=False)
    normalized_value: Mapped[str] = mapped_column(String(320), nullable=False)
    region: Mapped[str | None] = mapped_column(String(2), nullable=True)
    verified_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP(0)"),
    )

    @classmethod
    def from_domain(cls, contact: "UserContact") -> "UserContactModel":
        """Build the persistence model from a verified contact."""
        return cls(
            id=contact.id,
            user_id=contact.user_id,
            channel=contact.channel,
            normalized_value=contact.normalized_value,
            region=contact.region,
            verified_at=contact.verified_at,
            created_at=contact.created_at,
        )

    def to_domain(self) -> "UserContact":
        """Convert the persistence model to its domain representation."""
        from app.domain.identity.models.user_contact import UserContact
        return UserContact(
            id=self.id,
            user_id=self.user_id,
            channel=self.channel,
            normalized_value=self.normalized_value,
            region=self.region,
            verified_at=self.verified_at,
            created_at=self.created_at,
        )
