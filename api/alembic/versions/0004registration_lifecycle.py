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

"""Add verified contacts and account lifecycle fields.

Revision ID: 0004registration
Revises: 0003thirdparty
Create Date: 2026-12-03
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0004registration"
down_revision: Union[str, Sequence[str], None] = "0003thirdparty"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add lifecycle state and verified contact ownership."""
    op.add_column(
        "users",
        sa.Column("auth_version", sa.Integer(), server_default=sa.text("0"), nullable=False),
    )
    op.add_column("users", sa.Column("deletion_requested_at", sa.DateTime(), nullable=True))
    op.add_column("users", sa.Column("deletion_due_at", sa.DateTime(), nullable=True))
    op.create_index("ix_users_deletion_due_at", "users", ["deletion_due_at"], unique=False)
    op.create_table(
        "user_contacts",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=255), nullable=False),
        sa.Column("channel", sa.String(length=16), nullable=False),
        sa.Column("normalized_value", sa.String(length=320), nullable=False),
        sa.Column("region", sa.String(length=2), nullable=True),
        sa.Column("verified_at", sa.DateTime(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(),
            server_default=sa.text("CURRENT_TIMESTAMP(0)"), nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("channel", "normalized_value", name="uq_user_contacts_channel_value"),
        sa.UniqueConstraint("user_id", "channel", name="uq_user_contacts_user_channel"),
        comment="用户已验证联系方式",
    )
    op.create_index("ix_user_contacts_user_id", "user_contacts", ["user_id"], unique=False)


def downgrade() -> None:
    """Remove verified contact ownership and lifecycle fields."""
    op.drop_index("ix_user_contacts_user_id", table_name="user_contacts")
    op.drop_table("user_contacts")
    op.drop_index("ix_users_deletion_due_at", table_name="users")
    op.drop_column("users", "deletion_due_at")
    op.drop_column("users", "deletion_requested_at")
    op.drop_column("users", "auth_version")
