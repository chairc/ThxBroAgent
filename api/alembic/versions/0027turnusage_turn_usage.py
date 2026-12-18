#!/usr/bin/env python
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

"""每轮对话 token 统计与扣费明细表

Revision ID: 0027turnusage
Revises: 0026creditdecimal
Create Date: 2026-12-18 18:00:00.000000

记录每轮对话的用户/活跃组织、模型、prompt/cached/completion token、
计费基数、积分倍率、实际扣减积分、溢出 token 与分段扣减明细；
downgrade 逆序删除该表（索引随表删除）。
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0027turnusage"
down_revision: Union[str, Sequence[str], None] = "0026creditdecimal"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_table(table_name: str, offline_default: bool = False) -> bool:
    """判断表是否已存在（保证迁移幂等；离线模式返回给定默认值以输出预期 SQL）

    Args:
        table_name: 表名
        offline_default: 离线 SQL 模式下假定的是否存在状态
    """
    if op.get_context().as_sql:
        return offline_default
    inspector = sa.inspect(op.get_bind())
    return inspector.has_table(table_name)


def upgrade() -> None:
    """Upgrade schema."""
    if _has_table("llm_turn_usage", offline_default=False):
        return
    op.create_table(
        "llm_turn_usage",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=255), nullable=False),
        sa.Column("org_id", sa.String(length=255), nullable=True),
        sa.Column("session_id", sa.String(length=36), nullable=True),
        sa.Column("model_id", sa.String(length=36), nullable=True),
        sa.Column("model_name", sa.String(length=255), server_default=sa.text("''"), nullable=False),
        sa.Column("feature", sa.String(length=32), server_default=sa.text("'chat'"), nullable=False),
        sa.Column("request_count", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("prompt_tokens", sa.BigInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("cached_tokens", sa.BigInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("completion_tokens", sa.BigInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("billable_tokens", sa.Numeric(16, 4), server_default=sa.text("0"), nullable=False),
        sa.Column("credit_multiplier", sa.Numeric(12, 4), server_default=sa.text("1"), nullable=False),
        sa.Column("credits_consumed", sa.Numeric(14, 2), server_default=sa.text("0"), nullable=False),
        sa.Column("overflow_tokens", sa.Numeric(16, 4), server_default=sa.text("0"), nullable=False),
        sa.Column(
            "billing_detail", postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"), nullable=False,
        ),
        sa.Column(
            "created_at", sa.DateTime(),
            server_default=sa.text("CURRENT_TIMESTAMP(0)"), nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        comment="单轮对话 token 统计与扣费明细表",
    )
    op.create_index(
        "ix_llm_turn_usage_user_created", "llm_turn_usage", ["user_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_llm_turn_usage_org_created", "llm_turn_usage", ["org_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_llm_turn_usage_session_id", "llm_turn_usage", ["session_id"],
        unique=False,
    )


def downgrade() -> None:
    """Downgrade schema."""
    if _has_table("llm_turn_usage", offline_default=True):
        op.drop_table("llm_turn_usage")
