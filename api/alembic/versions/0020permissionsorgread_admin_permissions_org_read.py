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

"""新增 admin.permissions.org.read 权限码

Revision ID: 0020permissionsorgread
Revises: 0019orgownerfix
Create Date: 2026-12-15 16:00:00.000000

为平台角色新增组织角色权限目录读取码 `admin.permissions.org.read`，用于角色管理
中查看组织角色的权限显示；同步挂到平台内置 `super_admin` 角色（其他平台角色由
角色管理按需配置）。`downgrade` 删除角色映射与权限码。
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0020permissionsorgread"
down_revision: Union[str, Sequence[str], None] = "0019orgownerfix"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_PERMISSION: tuple[str, str, str, str, str, str] = (
    "admin.permissions.org.read",
    "admin.permissions.org",
    "read",
    "admin",
    "View organization role permissions",
    "View permissions available to organization roles",
)


def upgrade() -> None:
    """Upgrade schema."""
    bind = op.get_bind()
    code, resource, action, category, name, description = _PERMISSION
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
    role_id = bind.execute(
        sa.text(
            "SELECT id FROM roles WHERE org_id IS NULL AND scope = :scope AND key = :key"
        ),
        {"scope": "platform", "key": "super_admin"},
    ).scalar()
    if role_id:
        bind.execute(
            sa.text(
                "INSERT INTO role_permissions (role_id, permission_code) "
                "VALUES (:role_id, :code) ON CONFLICT DO NOTHING"
            ),
            {"role_id": role_id, "code": code},
        )


def downgrade() -> None:
    """Downgrade schema."""
    bind = op.get_bind()
    code = _PERMISSION[0]
    bind.execute(
        sa.text("DELETE FROM role_permissions WHERE permission_code = :code"),
        {"code": code},
    )
    bind.execute(
        sa.text("DELETE FROM permissions WHERE code = :code"),
        {"code": code},
    )
