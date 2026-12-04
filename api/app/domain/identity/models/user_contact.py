#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Verified user contact channel model."""
import uuid
from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field


class UserContact(BaseModel):
    """A normalized phone number or email verified by its owner."""

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    channel: Literal["phone", "email"]
    normalized_value: str
    region: Optional[str] = None
    verified_at: datetime
    created_at: Optional[datetime] = None
