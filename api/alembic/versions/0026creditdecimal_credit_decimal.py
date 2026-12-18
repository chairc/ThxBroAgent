# -*- coding: utf-8 -*-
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

"""积分额度与流水支持两位小数

Revision ID: 0026creditdecimal
Revises: 0025planuuid
Create Date: 2026-12-18 16:30:00.000000

- `credit_grants.amount / consumed` 由 integer 改为 numeric(14,2)；
- `credit_ledger.amount / balance_after` 由 integer 改为 numeric(14,2)；
- `downgrade` 四舍五入回 integer（小数部分会丢失）。
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0026creditdecimal"
down_revision: Union[str, Sequence[str], None] = "0025planuuid"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.alter_column(
        "credit_grants", "amount",
        existing_type=sa.Integer(), type_=sa.Numeric(14, 2),
        existing_nullable=False, postgresql_using="amount::numeric(14,2)",
    )
    op.alter_column(
        "credit_grants", "consumed",
        existing_type=sa.Integer(), type_=sa.Numeric(14, 2),
        existing_nullable=False, postgresql_using="consumed::numeric(14,2)",
    )
    op.alter_column(
        "credit_ledger", "amount",
        existing_type=sa.Integer(), type_=sa.Numeric(14, 2),
        existing_nullable=False, postgresql_using="amount::numeric(14,2)",
    )
    op.alter_column(
        "credit_ledger", "balance_after",
        existing_type=sa.Integer(), type_=sa.Numeric(14, 2),
        existing_nullable=True, postgresql_using="balance_after::numeric(14,2)",
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.alter_column(
        "credit_ledger", "balance_after",
        existing_type=sa.Numeric(14, 2), type_=sa.Integer(),
        existing_nullable=True, postgresql_using="round(balance_after)::integer",
    )
    op.alter_column(
        "credit_ledger", "amount",
        existing_type=sa.Numeric(14, 2), type_=sa.Integer(),
        existing_nullable=False, postgresql_using="round(amount)::integer",
    )
    op.alter_column(
        "credit_grants", "consumed",
        existing_type=sa.Numeric(14, 2), type_=sa.Integer(),
        existing_nullable=False, postgresql_using="round(consumed)::integer",
    )
    op.alter_column(
        "credit_grants", "amount",
        existing_type=sa.Numeric(14, 2), type_=sa.Integer(),
        existing_nullable=False, postgresql_using="round(amount)::integer",
    )
