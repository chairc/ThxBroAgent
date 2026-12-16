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

"""Add append-only authz audit events

Revision ID: 0017authzaudit
Revises: 0016authzdrivecodes
Create Date: 2026-12-14 12:00:00.000000

授权变更审计表：与业务写操作同事务追加，仅提供查询；不保存联系方式、
密钥或对象内容。`downgrade` 删除该表。
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0017authzaudit"
down_revision: Union[str, Sequence[str], None] = "0016authzdrivecodes"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "authz_audit_events",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("scope", sa.String(length=16), nullable=False),
        sa.Column("org_id", sa.String(length=36), nullable=True),
        sa.Column("actor_user_id", sa.String(length=255), nullable=False),
        sa.Column("actor_role", sa.String(length=32), nullable=False),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("target_type", sa.String(length=32), nullable=False),
        sa.Column("target_id", sa.String(length=64), nullable=True),
        sa.Column("target_user_id", sa.String(length=255), nullable=True),
        sa.Column("detail", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "occurred_at", sa.DateTime(),
            server_default=sa.text("CURRENT_TIMESTAMP(0)"), nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        comment="授权审计事件（append-only）",
    )
    op.create_index("ix_authz_audit_events_scope", "authz_audit_events", ["scope"])
    op.create_index("ix_authz_audit_events_org_id", "authz_audit_events", ["org_id"])
    op.create_index("ix_authz_audit_events_actor", "authz_audit_events", ["actor_user_id"])
    op.create_index("ix_authz_audit_events_action", "authz_audit_events", ["action"])
    op.create_index("ix_authz_audit_events_target_user", "authz_audit_events", ["target_user_id"])
    op.create_index("ix_authz_audit_events_occurred_at", "authz_audit_events", ["occurred_at"])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_authz_audit_events_occurred_at", table_name="authz_audit_events")
    op.drop_index("ix_authz_audit_events_target_user", table_name="authz_audit_events")
    op.drop_index("ix_authz_audit_events_action", table_name="authz_audit_events")
    op.drop_index("ix_authz_audit_events_actor", table_name="authz_audit_events")
    op.drop_index("ix_authz_audit_events_org_id", table_name="authz_audit_events")
    op.drop_index("ix_authz_audit_events_scope", table_name="authz_audit_events")
    op.drop_table("authz_audit_events")
