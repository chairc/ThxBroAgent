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

"""permission enforce: new permission codes and platform role defaults

Revision ID: 0012permissionenforce
Revises: 0011platformrole
Create Date: 2026-12-11 18:00:00.000000

为接口 RBAC 鉴权补充两个权限码，并给平台角色写入默认权限：
- `super_admin`：全部权限码（仅用于预览展示，运行时直通）
- `admin`：与平台管理员当前可到达的管理端点对齐，避免开启鉴权后误锁
- `user`：保持无权限码

`downgrade` 会删除三个平台角色的全部映射，再删除两个新权限码；管理员
在升级后对平台角色做过的自定义映射不会保留。
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0012permissionenforce"
down_revision: Union[str, Sequence[str], None] = "0011platformrole"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_NEW_PERMISSIONS: tuple[dict[str, object], ...] = (
    {
        "code": "admin.settings.read",
        "resource": "admin.settings",
        "action": "read",
        "category": "admin",
        "name": "View settings",
        "description": "View platform settings",
        "is_builtin": True,
    },
    {
        "code": "admin.content.write",
        "resource": "admin.content",
        "action": "write",
        "category": "admin",
        "name": "Moderate content",
        "description": "Archive user memories and skills",
        "is_builtin": True,
    },
)

_PLATFORM_ADMIN_CODES: tuple[str, ...] = (
    "admin.users.read",
    "admin.content.write",
    "admin.settings.read",
    "admin.settings.write",
    "asset.bot.read",
    "asset.mcp.read",
    "asset.mcp.write",
    "asset.a2a.read",
    "asset.a2a.write",
    "asset.skill.read",
    "asset.skill.write",
)


def _platform_role_ids(bind) -> dict[str, str]:
    """读取平台角色 key → id 映射

    Args:
        bind: 数据库连接
    """
    rows = bind.execute(sa.text(
        "SELECT key, id FROM roles WHERE scope = 'platform' AND org_id IS NULL"
    )).all()
    return {key: role_id for key, role_id in rows}


def _grant_codes(bind, role_id: str, codes: Sequence[str]) -> None:
    """幂等写入角色权限映射

    Args:
        bind: 数据库连接
        role_id: 角色 ID
        codes: 权限码
    """
    for code in codes:
        bind.execute(
            sa.text(
                "INSERT INTO role_permissions (role_id, permission_code) "
                "VALUES (:role_id, :code) ON CONFLICT DO NOTHING"
            ),
            {"role_id": role_id, "code": code},
        )


def upgrade() -> None:
    """Upgrade schema."""
    bind = op.get_bind()

    for permission in _NEW_PERMISSIONS:
        bind.execute(
            sa.text(
                "INSERT INTO permissions "
                "(code, resource, action, category, name, description, is_builtin) "
                "VALUES (:code, :resource, :action, :category, :name, :description, :is_builtin) "
                "ON CONFLICT (code) DO NOTHING"
            ),
            permission,
        )

    role_ids = _platform_role_ids(bind)
    all_codes = bind.execute(sa.text("SELECT code FROM permissions")).scalars().all()

    super_admin_id = role_ids.get("super_admin")
    if super_admin_id:
        _grant_codes(bind, super_admin_id, all_codes)

    admin_id = role_ids.get("admin")
    if admin_id:
        available = set(all_codes)
        _grant_codes(
            bind,
            admin_id,
            [code for code in _PLATFORM_ADMIN_CODES if code in available],
        )


def downgrade() -> None:
    """Downgrade schema."""
    bind = op.get_bind()

    for role_id in _platform_role_ids(bind).values():
        bind.execute(
            sa.text("DELETE FROM role_permissions WHERE role_id = :role_id"),
            {"role_id": role_id},
        )

    for permission in _NEW_PERMISSIONS:
        bind.execute(
            sa.text("DELETE FROM permissions WHERE code = :code"),
            {"code": permission["code"]},
        )
