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

"""skills.description 扩宽至 varchar(1000)

Revision ID: 0002skillsdesc
Revises: 0001baseline
Create Date: 2026-11-30 10:00:00.000000

技能包上传的 description 可达 1000 字符(与 spec_validator.SKILL_DESCRIPTION_MAX_LENGTH 一致),
原 varchar(200) 会被写入链路截断。varchar 放宽在 PostgreSQL 中只改元数据, 不重写表。
downgrade 窄化到 200 会截断超长描述, 使用 left() 保留前 200 字符以保证回滚可执行。
"""
from typing import Optional, Sequence, Union

from alembic import context, op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '0002skillsdesc'
down_revision: Union[str, Sequence[str], None] = '0001baseline'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TABLE = "skills"
_COLUMN = "description"
_BASELINE_LENGTH = 200
_TARGET_LENGTH = 1000


def _current_length() -> Optional[int]:
    """查询当前列宽; 离线模式无法反射时返回 None"""
    if context.is_offline_mode():
        return None
    for column in sa.inspect(op.get_bind()).get_columns(_TABLE):
        if column["name"] == _COLUMN:
            return getattr(column["type"], "length", None)
    return None


def upgrade() -> None:
    """Upgrade schema."""
    length = _current_length()
    if length is not None and length >= _TARGET_LENGTH:
        return
    op.alter_column(
        _TABLE, _COLUMN,
        existing_type=sa.String(length=length or _BASELINE_LENGTH),
        type_=sa.String(length=_TARGET_LENGTH),
        existing_nullable=False,
    )


def downgrade() -> None:
    """Downgrade schema."""
    length = _current_length()
    if length is not None and length <= _BASELINE_LENGTH:
        return
    op.alter_column(
        _TABLE, _COLUMN,
        existing_type=sa.String(length=length or _TARGET_LENGTH),
        type_=sa.String(length=_BASELINE_LENGTH),
        existing_nullable=False,
        postgresql_using=f"left({_COLUMN}, {_BASELINE_LENGTH})",
    )
