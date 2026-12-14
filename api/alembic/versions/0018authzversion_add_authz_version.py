"""Add authz_version to users for permission snapshot keys

Revision ID: 0018authzversion
Revises: 0017authzaudit
Create Date: 2026-12-14 13:00:00.000000

授权快照版本：角色 / 授予 / 成员变更与业务同事务递增，用于缓存键版本化；
`downgrade` 删除该列。
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0018authzversion"
down_revision: Union[str, Sequence[str], None] = "0017authzaudit"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "users",
        sa.Column(
            "authz_version",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("1"),
        ),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("users", "authz_version")
