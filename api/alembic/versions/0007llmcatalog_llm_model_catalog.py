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

"""llm model catalog: models, daily usage and call audit

Revision ID: 0007llmcatalog
Revises: 0006emailcontacts
Create Date: 2026-12-09 10:00:00.000000

模型配置从 config.yaml 迁移到数据库：官方模型与个人模型同表（scope 区分），
密钥加密列落库；配套按天用量聚合与逐轮审计两张表。
downgrade 逆序删表（索引随表删除）。
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '0007llmcatalog'
down_revision: Union[str, Sequence[str], None] = '0006emailcontacts'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'llm_models',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('scope', sa.String(length=16), nullable=False),
        sa.Column('owner_user_id', sa.String(length=255), nullable=True),
        sa.Column('display_name', sa.String(length=128), nullable=False),
        sa.Column('provider', sa.String(length=32), server_default=sa.text("'openai'"), nullable=False),
        sa.Column('base_url', sa.String(length=512), nullable=False),
        sa.Column('model_name', sa.String(length=255), nullable=False),
        sa.Column('api_key_cipher', sa.Text(), nullable=True),
        sa.Column('api_key_hint', sa.String(length=16), nullable=True),
        sa.Column('context_window', sa.Integer(), server_default=sa.text('64000'), nullable=False),
        sa.Column('max_output_tokens', sa.Integer(), server_default=sa.text('8192'), nullable=False),
        sa.Column('supports_vision', sa.String(length=8), server_default=sa.text("'auto'"), nullable=False),
        sa.Column('supports_tools', sa.Boolean(), server_default=sa.text('true'), nullable=False),
        sa.Column('supports_thinking', sa.Boolean(), server_default=sa.text('true'), nullable=False),
        sa.Column('is_default', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        sa.Column('enabled', sa.Boolean(), server_default=sa.text('true'), nullable=False),
        sa.Column('daily_request_limit', sa.Integer(), server_default=sa.text('0'), nullable=False),
        sa.Column('daily_token_limit', sa.Integer(), server_default=sa.text('0'), nullable=False),
        sa.Column('health_status', sa.String(length=16), server_default=sa.text("'unknown'"), nullable=False),
        sa.Column('health_checked_at', sa.DateTime(), nullable=True),
        sa.Column('health_error', sa.Text(), nullable=True),
        sa.Column('params', postgresql.JSONB(astext_type=sa.Text()),
                  server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column('created_at', sa.DateTime(), server_default=sa.text('CURRENT_TIMESTAMP(0)'), nullable=False),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.text('CURRENT_TIMESTAMP(0)'), nullable=False),
        sa.ForeignKeyConstraint(['owner_user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        comment='模型目录表(官方与个人模型同表)',
    )
    op.create_index('ix_llm_models_scope', 'llm_models', ['scope'], unique=False)
    op.create_index('ix_llm_models_owner_user_id', 'llm_models', ['owner_user_id'], unique=False)
    op.create_index(
        'uq_llm_models_official_name', 'llm_models', ['display_name'], unique=True,
        postgresql_where=sa.text("scope = 'official'"),
    )
    op.create_index(
        'uq_llm_models_personal_name', 'llm_models', ['owner_user_id', 'display_name'],
        unique=True, postgresql_where=sa.text("scope = 'personal'"),
    )
    op.create_index(
        'uq_llm_models_official_default', 'llm_models', ['is_default'], unique=True,
        postgresql_where=sa.text("scope = 'official' AND is_default"),
    )
    op.create_index(
        'uq_llm_models_personal_default', 'llm_models', ['owner_user_id'], unique=True,
        postgresql_where=sa.text("scope = 'personal' AND is_default"),
    )

    op.create_table(
        'llm_usage_daily',
        sa.Column('user_id', sa.String(length=255), nullable=False),
        sa.Column('model_id', sa.String(length=36), nullable=False),
        sa.Column('usage_date', sa.Date(), nullable=False),
        sa.Column('request_count', sa.Integer(), server_default=sa.text('0'), nullable=False),
        sa.Column('prompt_tokens', sa.BigInteger(), server_default=sa.text('0'), nullable=False),
        sa.Column('completion_tokens', sa.BigInteger(), server_default=sa.text('0'), nullable=False),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.text('CURRENT_TIMESTAMP(0)'), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['model_id'], ['llm_models.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('user_id', 'model_id', 'usage_date'),
        comment='模型用量按天聚合表',
    )
    op.create_index('ix_llm_usage_daily_usage_date', 'llm_usage_daily', ['usage_date'], unique=False)
    op.create_index(
        'ix_llm_usage_daily_model_date', 'llm_usage_daily', ['model_id', 'usage_date'], unique=False,
    )

    op.create_table(
        'llm_call_audit',
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('user_id', sa.String(length=255), nullable=True),
        sa.Column('model_id', sa.String(length=36), nullable=True),
        sa.Column('model_name', sa.String(length=255), nullable=False),
        sa.Column('scope', sa.String(length=16), nullable=False),
        sa.Column('session_id', sa.String(length=36), nullable=True),
        sa.Column('request_count', sa.Integer(), server_default=sa.text('1'), nullable=False),
        sa.Column('prompt_tokens', sa.BigInteger(), server_default=sa.text('0'), nullable=False),
        sa.Column('completion_tokens', sa.BigInteger(), server_default=sa.text('0'), nullable=False),
        sa.Column('latency_ms', sa.Integer(), server_default=sa.text('0'), nullable=False),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.Column('error_code', sa.String(length=64), nullable=True),
        sa.Column('created_at', sa.DateTime(), server_default=sa.text('CURRENT_TIMESTAMP(0)'), nullable=False),
        sa.ForeignKeyConstraint(['model_id'], ['llm_models.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        comment='模型调用逐轮审计表',
    )
    op.create_index('ix_llm_call_audit_created_at', 'llm_call_audit', ['created_at'], unique=False)
    op.create_index('ix_llm_call_audit_session_id', 'llm_call_audit', ['session_id'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index('ix_llm_call_audit_session_id', table_name='llm_call_audit')
    op.drop_index('ix_llm_call_audit_created_at', table_name='llm_call_audit')
    op.drop_table('llm_call_audit')
    op.drop_index('ix_llm_usage_daily_model_date', table_name='llm_usage_daily')
    op.drop_index('ix_llm_usage_daily_usage_date', table_name='llm_usage_daily')
    op.drop_table('llm_usage_daily')
    op.drop_index('uq_llm_models_personal_default', table_name='llm_models')
    op.drop_index('uq_llm_models_official_default', table_name='llm_models')
    op.drop_index('uq_llm_models_personal_name', table_name='llm_models')
    op.drop_index('uq_llm_models_official_name', table_name='llm_models')
    op.drop_index('ix_llm_models_owner_user_id', table_name='llm_models')
    op.drop_index('ix_llm_models_scope', table_name='llm_models')
    op.drop_table('llm_models')
