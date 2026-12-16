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

"""Retire library action codes after admin drive routes moved to admin.drive

Revision ID: 0016authzdrivecodes
Revises: 0015authzconsolidation
Create Date: 2026-12-14 11:00:00.000000

`/admin/drive/*` 已改用 `admin.drive.read/write`，`library.read/write` 在服务端
再无任何消费点，按规格退役；资料库访问仍由对象归属与分享 ACL 判定。

`downgrade` 重建这两个权限码，并把它们恢复到组织 member / reading_member 模板。
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0016authzdrivecodes"
down_revision: Union[str, Sequence[str], None] = "0015authzconsolidation"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_RETIRED_CODES: tuple[tuple[str, str, str, str, str, str], ...] = (
    ("library.read", "library", "read", "library", "View library", "Browse and download library files"),
    ("library.write", "library", "write", "library", "Edit library", "Upload, move and delete library files"),
)

_TEMPLATE_RESTORE: dict[str, tuple[str, ...]] = {
    "member": ("library.read", "library.write"),
    "reading_member": ("library.read",),
}


def _system_role_id(bind, key: str) -> Union[str, None]:
    """查询组织系统模板角色 ID

    Args:
        bind: 数据库连接
        key: 角色标识
    """
    return bind.execute(
        sa.text(
            "SELECT id FROM roles "
            "WHERE org_id IS NULL AND scope = 'organization' AND key = :key"
        ),
        {"key": key},
    ).scalar()


def upgrade() -> None:
    """Upgrade schema."""
    bind = op.get_bind()
    for code, *_rest in _RETIRED_CODES:
        bind.execute(
            sa.text("DELETE FROM role_permissions WHERE permission_code = :code"),
            {"code": code},
        )
        bind.execute(sa.text("DELETE FROM permissions WHERE code = :code"), {"code": code})


def downgrade() -> None:
    """Downgrade schema."""
    bind = op.get_bind()
    for code, resource, action, category, name, description in _RETIRED_CODES:
        bind.execute(
            sa.text(
                "INSERT INTO permissions "
                "(code, resource, action, category, name, description, is_builtin) "
                "VALUES (:code, :resource, :action, :category, :name, :description, true) "
                "ON CONFLICT (code) DO NOTHING"
            ),
            {
                "code": code,
                "resource": resource,
                "action": action,
                "category": category,
                "name": name,
                "description": description,
            },
        )
    for key, codes in _TEMPLATE_RESTORE.items():
        role_id = _system_role_id(bind, key)
        if not role_id:
            continue
        for code in codes:
            bind.execute(
                sa.text(
                    "INSERT INTO role_permissions (role_id, permission_code) "
                    "VALUES (:role_id, :code) ON CONFLICT DO NOTHING"
                ),
                {"role_id": role_id, "code": code},
            )
