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

"""套餐积分体系：额度授予表、流水表、计划类别列与注册赠送种子计划

Revision ID: 0024plancredits
Revises: 0023assetfrontendpermissions
Create Date: 2026-12-18 10:00:00.000000

- 新增 `credit_grants`（周期额度/积分授予）与 `credit_ledger`（流水）两张表；
- `plans` 新增 `scope` 列（personal/organization/both），存量计划回填 `both`；
- 种子内置注册赠送计划 `signup_gift`（2000 积分 / 30 天有效）。

`downgrade` 逆序删除种子计划、列与表。
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, insert as pg_insert

# revision identifiers, used by Alembic.
revision: str = "0024plancredits"
down_revision: Union[str, Sequence[str], None] = "0023assetfrontendpermissions"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_SIGNUP_PLAN_KEY = "signup_gift"
_SIGNUP_PLAN_ENTITLEMENTS: tuple[tuple[str, str, object], ...] = (
    ("credits.signup_grant", "int", 2000),
    ("credits.signup_valid_days", "int", 30),
)


def _has_table(table_name: str) -> bool:
    """判断表是否已存在（保证迁移幂等）"""
    inspector = sa.inspect(op.get_bind())
    return inspector.has_table(table_name)


def _has_column(table_name: str, column_name: str) -> bool:
    """判断列是否已存在（保证迁移幂等）"""
    inspector = sa.inspect(op.get_bind())
    return any(column["name"] == column_name for column in inspector.get_columns(table_name))


def upgrade() -> None:
    """Upgrade schema."""
    if not _has_table("credit_grants"):
        op.create_table(
            "credit_grants",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("owner_type", sa.String(length=16), nullable=False),
            sa.Column("owner_id", sa.String(length=255), nullable=False),
            sa.Column("source", sa.String(length=24), nullable=False),
            sa.Column("plan_key", sa.String(length=64), nullable=True),
            sa.Column("source_ref", sa.String(length=128), nullable=True),
            sa.Column("amount", sa.Integer(), server_default=sa.text("0"), nullable=False),
            sa.Column("consumed", sa.Integer(), server_default=sa.text("0"), nullable=False),
            sa.Column("period_start", sa.DateTime(), nullable=True),
            sa.Column("period_end", sa.DateTime(), nullable=True),
            sa.Column("status", sa.String(length=16), server_default=sa.text("'active'"), nullable=False),
            sa.Column("created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP(0)"), nullable=False),
            sa.Column("updated_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP(0)"), nullable=False),
            sa.PrimaryKeyConstraint("id", name="pk_credit_grants_id"),
            comment="积分额度授予表",
        )
    op.create_index(
        "ux_credit_grants_plan_cycle", "credit_grants",
        ["owner_type", "owner_id", "plan_key", "period_start"],
        unique=True, postgresql_where=sa.text("source = 'plan_cycle'"),
    )
    op.create_index(
        "ux_credit_grants_source_ref", "credit_grants",
        ["owner_type", "owner_id", "source", "source_ref"],
        unique=True,
        postgresql_where=sa.text("source <> 'plan_cycle' AND source_ref IS NOT NULL"),
    )
    op.create_index(
        "ix_credit_grants_owner", "credit_grants",
        ["owner_type", "owner_id", "source", "status", "period_end"],
    )

    if not _has_table("credit_ledger"):
        op.create_table(
            "credit_ledger",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("owner_type", sa.String(length=16), nullable=False),
            sa.Column("owner_id", sa.String(length=255), nullable=False),
            sa.Column("grant_id", sa.String(length=36), nullable=True),
            sa.Column("plan_key", sa.String(length=64), nullable=True),
            sa.Column("direction", sa.String(length=16), nullable=False),
            sa.Column("amount", sa.Integer(), server_default=sa.text("0"), nullable=False),
            sa.Column("reason", sa.String(length=64), server_default=sa.text("''"), nullable=False),
            sa.Column("ref_type", sa.String(length=32), nullable=True),
            sa.Column("ref_id", sa.String(length=128), nullable=True),
            sa.Column("balance_after", sa.Integer(), nullable=True),
            sa.Column("created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP(0)"), nullable=False),
            sa.PrimaryKeyConstraint("id", name="pk_credit_ledger_id"),
            comment="积分额度流水表",
        )
    op.create_index(
        "ix_credit_ledger_owner", "credit_ledger",
        ["owner_type", "owner_id", "created_at"],
    )

    if not _has_column("plans", "scope"):
        op.add_column(
            "plans",
            sa.Column("scope", sa.String(length=16), server_default=sa.text("'both'"), nullable=False),
        )
        op.execute("UPDATE plans SET scope = 'both' WHERE scope IS NULL")

    seed_plan()


def seed_plan() -> None:
    """写入内置注册赠送计划（幂等）"""
    plans_table = sa.table(
        "plans",
        sa.column("key", sa.String),
        sa.column("name", sa.String),
        sa.column("rank", sa.Integer),
        sa.column("description", sa.String),
        sa.column("is_default", sa.Boolean),
        sa.column("is_public", sa.Boolean),
        sa.column("status", sa.String),
        sa.column("scope", sa.String),
    )
    op.execute(
        pg_insert(plans_table).values(
            key=_SIGNUP_PLAN_KEY,
            name="Signup Gift",
            rank=0,
            description="Signup bonus: 2000 credits valid for 30 days",
            is_default=False,
            is_public=False,
            status="active",
            scope="personal",
        ).on_conflict_do_nothing(index_elements=["key"])
    )
    entitlements_table = sa.table(
        "plan_entitlements",
        sa.column("plan_key", sa.String),
        sa.column("entitlement_key", sa.String),
        sa.column("value_type", sa.String),
        sa.column("value_json", JSONB),
        sa.column("description", sa.String),
    )
    for entitlement_key, value_type, value in _SIGNUP_PLAN_ENTITLEMENTS:
        op.execute(
            pg_insert(entitlements_table).values(
                plan_key=_SIGNUP_PLAN_KEY,
                entitlement_key=entitlement_key,
                value_type=value_type,
                value_json=value,
                description="",
            ).on_conflict_do_nothing(index_elements=["plan_key", "entitlement_key"])
        )


def downgrade() -> None:
    """Downgrade schema."""
    op.execute(
        sa.text("DELETE FROM plan_entitlements WHERE plan_key = :key").bindparams(
            key=_SIGNUP_PLAN_KEY,
        )
    )
    op.execute(
        sa.text("DELETE FROM plans WHERE key = :key AND NOT EXISTS ("
                "SELECT 1 FROM subscriptions WHERE subscriptions.plan_key = :key)"
                ).bindparams(key=_SIGNUP_PLAN_KEY)
    )
    if _has_column("plans", "scope"):
        op.drop_column("plans", "scope")
    if _has_table("credit_ledger"):
        op.drop_index("ix_credit_ledger_owner", table_name="credit_ledger")
        op.drop_table("credit_ledger")
    if _has_table("credit_grants"):
        for index_name in (
            "ix_credit_grants_owner",
            "ux_credit_grants_source_ref",
            "ux_credit_grants_plan_cycle",
        ):
            op.drop_index(index_name, table_name="credit_grants")
        op.drop_table("credit_grants")
