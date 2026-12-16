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

"""platform role: link users.role to roles table

Revision ID: 0011platformrole
Revises: 0010userorgrbac
Create Date: 2026-12-11 16:00:00.000000

给 `roles` 增加 `scope` 列，区分平台角色与组织角色，并写入
`super_admin` / `admin` / `user` 三个平台角色，使 `users.role` 的取值
在角色表中有一条可读、可改名的记录。

平台角色的 `key` 与 `users.role` 取值同名，可能与组织模板角色（同为
`org_id IS NULL`）重名，因此把系统角色的唯一索引从 `(key)` 调整为
`(scope, key)`，两套记录互不冲突。

只新增列与种子，不改 `users` 表结构与既有取值；downgrade 删除种子后移除列。
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0011platformrole"
down_revision: Union[str, Sequence[str], None] = "0010userorgrbac"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# (id, key, name, description)
_PLATFORM_ROLES: tuple[tuple[str, str, str, str], ...] = (
    ("role-platform-super_admin", "super_admin", "Super Admin", "Platform-wide administrator"),
    ("role-platform-admin", "admin", "Platform Admin", "Manages a bound platform service"),
    ("role-platform-user", "user", "Standard User", "Uses authorized platform capabilities"),
)


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "roles",
        sa.Column(
            "scope", sa.String(length=16),
            server_default=sa.text("'organization'"), nullable=False,
        ),
    )
    op.create_index("ix_roles_scope", "roles", ["scope"])
    # 平台角色与组织模板角色都在 org_id IS NULL 下，唯一性需带上 scope
    op.drop_index("ux_roles_system_key", table_name="roles")
    op.create_index(
        "ux_roles_system_scope_key",
        "roles",
        ["scope", "key"],
        unique=True,
        postgresql_where=sa.text("org_id IS NULL"),
    )

    roles = sa.table(
        "roles",
        sa.column("id", sa.String),
        sa.column("org_id", sa.String),
        sa.column("key", sa.String),
        sa.column("name", sa.String),
        sa.column("description", sa.Text),
        sa.column("is_system", sa.Boolean),
        sa.column("scope", sa.String),
    )
    existing = set(op.get_bind().execute(
        sa.text("SELECT key FROM roles WHERE scope = 'platform'")
    ).scalars().all())
    rows = [
        {
            "id": role_id,
            "org_id": None,
            "key": key,
            "name": name,
            "description": description,
            "is_system": True,
            "scope": "platform",
        }
        for role_id, key, name, description in _PLATFORM_ROLES
        if key not in existing
    ]
    if rows:
        op.bulk_insert(roles, rows)


def downgrade() -> None:
    """Downgrade schema."""
    op.execute(
        sa.text("DELETE FROM roles WHERE scope = 'platform' AND org_id IS NULL")
    )
    op.drop_index("ux_roles_system_scope_key", table_name="roles")
    op.drop_index("ix_roles_scope", table_name="roles")
    op.drop_column("roles", "scope")
    op.create_index(
        "ux_roles_system_key",
        "roles",
        ["key"],
        unique=True,
        postgresql_where=sa.text("org_id IS NULL"),
    )
