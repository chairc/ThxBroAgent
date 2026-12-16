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

"""library drive: file library tables

Revision ID: 0009librarydrive
Revises: 0008userassistantstyle
Create Date: 2026-12-11 10:00:00.000000

资料库-文件库：新增树节点、文本正文、站内共享、外链、收藏、用量与配额七张表。
只新增表与索引，不修改既有表；downgrade 逆序删表即可完整回退。
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '0009librarydrive'
down_revision: Union[str, Sequence[str], None] = '0008userassistantstyle'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'drive_entries',
        sa.Column('id', sa.String(length=255), nullable=False),
        sa.Column('owner_id', sa.String(length=255), nullable=False),
        sa.Column('parent_id', sa.String(length=255), nullable=True),
        sa.Column('entry_type', sa.String(length=20), server_default=sa.text("'file'"), nullable=False),
        sa.Column('name', sa.String(length=512), nullable=False),
        sa.Column('extension', sa.String(length=64), server_default=sa.text("''::character varying"), nullable=False),
        sa.Column('mime_type', sa.String(length=255), server_default=sa.text("''::character varying"), nullable=False),
        sa.Column('size_bytes', sa.BigInteger(), server_default=sa.text('0'), nullable=False),
        sa.Column('file_id', sa.String(length=255), nullable=True),
        sa.Column('content_kind', sa.String(length=20), server_default=sa.text("'binary'"), nullable=False),
        sa.Column('content_hash', sa.String(length=64), server_default=sa.text("''::character varying"), nullable=False),
        sa.Column('index_status', sa.String(length=20), server_default=sa.text("'ready'"), nullable=False),
        sa.Column('created_at', sa.DateTime(), server_default=sa.text('CURRENT_TIMESTAMP(0)'), nullable=False),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.text('CURRENT_TIMESTAMP(0)'), nullable=False),
        sa.ForeignKeyConstraint(
            ['file_id'], ['files.id'],
            name='fk_drive_entries_file', ondelete='CASCADE',
        ),
        sa.ForeignKeyConstraint(
            ['parent_id'], ['drive_entries.id'],
            name='fk_drive_entries_parent', ondelete='CASCADE',
        ),
        sa.PrimaryKeyConstraint('id', name='pk_drive_entries_id'),
        comment='文件库树节点表',
    )
    op.create_index('ix_drive_entries_owner_id', 'drive_entries', ['owner_id'])
    op.create_index('ix_drive_entries_parent_id', 'drive_entries', ['parent_id'])
    op.create_index('ix_drive_entries_owner_parent', 'drive_entries', ['owner_id', 'parent_id'])
    op.create_index('ix_drive_entries_file_id', 'drive_entries', ['file_id'])
    op.create_index(
        'ux_drive_entries_owner_parent_name',
        'drive_entries',
        ['owner_id', 'parent_id', 'name'],
        unique=True,
        postgresql_where=sa.text('parent_id IS NOT NULL'),
    )
    op.create_index(
        'ux_drive_entries_owner_root_name',
        'drive_entries',
        ['owner_id', 'name'],
        unique=True,
        postgresql_where=sa.text('parent_id IS NULL'),
    )

    op.create_table(
        'drive_contents',
        sa.Column('entry_id', sa.String(length=255), nullable=False),
        sa.Column('text_content', sa.Text(), server_default=sa.text("''::text"), nullable=False),
        sa.Column('char_count', sa.Integer(), server_default=sa.text('0'), nullable=False),
        sa.Column('search_vector', postgresql.TSVECTOR(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.text('CURRENT_TIMESTAMP(0)'), nullable=False),
        sa.ForeignKeyConstraint(
            ['entry_id'], ['drive_entries.id'],
            name='fk_drive_contents_entry', ondelete='CASCADE',
        ),
        sa.PrimaryKeyConstraint('entry_id', name='pk_drive_contents_entry_id'),
        comment='文件库文本正文表',
    )
    op.create_index(
        'ix_drive_contents_search_vector',
        'drive_contents',
        ['search_vector'],
        postgresql_using='gin',
    )

    op.create_table(
        'drive_shares',
        sa.Column('id', sa.String(length=255), nullable=False),
        sa.Column('entry_id', sa.String(length=255), nullable=False),
        sa.Column('grantee_user_id', sa.String(length=255), nullable=False),
        sa.Column('permission', sa.String(length=20), server_default=sa.text("'viewer'"), nullable=False),
        sa.Column('created_by', sa.String(length=255), nullable=False),
        sa.Column('created_at', sa.DateTime(), server_default=sa.text('CURRENT_TIMESTAMP(0)'), nullable=False),
        sa.ForeignKeyConstraint(
            ['entry_id'], ['drive_entries.id'],
            name='fk_drive_shares_entry', ondelete='CASCADE',
        ),
        sa.PrimaryKeyConstraint('id', name='pk_drive_shares_id'),
        sa.UniqueConstraint('entry_id', 'grantee_user_id', name='uq_drive_shares_entry_grantee'),
        comment='文件库站内共享表',
    )
    op.create_index('ix_drive_shares_grantee_user_id', 'drive_shares', ['grantee_user_id'])

    op.create_table(
        'drive_share_links',
        sa.Column('id', sa.String(length=255), nullable=False),
        sa.Column('entry_id', sa.String(length=255), nullable=False),
        sa.Column('token', sa.String(length=128), nullable=False),
        sa.Column('permission', sa.String(length=20), server_default=sa.text("'viewer'"), nullable=False),
        sa.Column('expires_at', sa.DateTime(), nullable=True),
        sa.Column('password_hash', sa.String(length=255), server_default=sa.text("''::character varying"), nullable=False),
        sa.Column('revoked_at', sa.DateTime(), nullable=True),
        sa.Column('created_by', sa.String(length=255), nullable=False),
        sa.Column('created_at', sa.DateTime(), server_default=sa.text('CURRENT_TIMESTAMP(0)'), nullable=False),
        sa.ForeignKeyConstraint(
            ['entry_id'], ['drive_entries.id'],
            name='fk_drive_share_links_entry', ondelete='CASCADE',
        ),
        sa.PrimaryKeyConstraint('id', name='pk_drive_share_links_id'),
        sa.UniqueConstraint('token', name='uq_drive_share_links_token'),
        comment='文件库外链分享表',
    )
    op.create_index('ix_drive_share_links_entry_id', 'drive_share_links', ['entry_id'])

    op.create_table(
        'drive_favorites',
        sa.Column('user_id', sa.String(length=255), nullable=False),
        sa.Column('entry_id', sa.String(length=255), nullable=False),
        sa.Column('created_at', sa.DateTime(), server_default=sa.text('CURRENT_TIMESTAMP(0)'), nullable=False),
        sa.ForeignKeyConstraint(
            ['entry_id'], ['drive_entries.id'],
            name='fk_drive_favorites_entry', ondelete='CASCADE',
        ),
        sa.PrimaryKeyConstraint('user_id', 'entry_id', name='pk_drive_favorites'),
        comment='文件库收藏表',
    )
    op.create_index('ix_drive_favorites_entry_id', 'drive_favorites', ['entry_id'])

    op.create_table(
        'drive_usage',
        sa.Column('user_id', sa.String(length=255), nullable=False),
        sa.Column('used_bytes', sa.BigInteger(), server_default=sa.text('0'), nullable=False),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.text('CURRENT_TIMESTAMP(0)'), nullable=False),
        sa.PrimaryKeyConstraint('user_id', name='pk_drive_usage_user_id'),
        comment='文件库用户用量表',
    )

    op.create_table(
        'drive_user_quotas',
        sa.Column('user_id', sa.String(length=255), nullable=False),
        sa.Column('quota_bytes', sa.BigInteger(), server_default=sa.text('0'), nullable=False),
        sa.Column('updated_by', sa.String(length=255), server_default=sa.text("''::character varying"), nullable=False),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.text('CURRENT_TIMESTAMP(0)'), nullable=False),
        sa.PrimaryKeyConstraint('user_id', name='pk_drive_user_quotas_user_id'),
        comment='文件库单用户配额表',
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('drive_user_quotas')
    op.drop_table('drive_usage')
    op.drop_table('drive_favorites')
    op.drop_table('drive_share_links')
    op.drop_table('drive_shares')
    op.drop_table('drive_contents')
    op.drop_table('drive_entries')
