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

"""user assistant style: per-user tone and persona preferences

Revision ID: 0008userassistantstyle
Revises: 0007llmcatalog
Create Date: 2026-12-10 10:00:00.000000

设置-个性化：用户回复语气与人设落库为 JSONB 覆盖项，缺键由读侧按默认值回落。
仅新增一列（非空默认 '{}'），无数据回填；downgrade 删列即可完整回退。
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '0008userassistantstyle'
down_revision: Union[str, Sequence[str], None] = '0007llmcatalog'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        'users',
        sa.Column(
            'assistant_style',
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
            comment='助理风格与人设设置(JSONB覆盖项)',
        ),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('users', 'assistant_style')
