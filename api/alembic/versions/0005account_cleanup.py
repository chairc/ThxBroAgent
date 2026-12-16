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

"""Add account deletion restore state and cleanup lease fields.

Revision ID: 0005cleanup
Revises: 0004registration
Create Date: 2026-12-04
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0005cleanup"
down_revision: Union[str, Sequence[str], None] = "0004registration"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add fields required to restore accounts and to coordinate cleanup workers."""
    op.add_column("users", sa.Column("deletion_original_active", sa.Boolean(), nullable=True))
    op.add_column("users", sa.Column("deletion_cleanup_claimed_at", sa.DateTime(), nullable=True))
    op.add_column(
        "users",
        sa.Column(
            "deletion_cleanup_attempts",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
    )


def downgrade() -> None:
    """Remove cleanup coordination and restore fields."""
    op.drop_column("users", "deletion_cleanup_attempts")
    op.drop_column("users", "deletion_cleanup_claimed_at")
    op.drop_column("users", "deletion_original_active")
