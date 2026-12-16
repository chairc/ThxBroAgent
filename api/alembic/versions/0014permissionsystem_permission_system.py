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

"""permission system v2: active organization and permission catalog

Revision ID: 0014permissionsystem
Revises: 0013unbindplatform
Create Date: 2026-12-11 20:00:00.000000

本轮把权限系统切换为默认生效，并补齐组织自助管理所需的数据：
- `users.active_org_id`：个人设置中切换组织的持久化字段；
- 组织系统模板 `viewer` 改名为 `reading_member`（在读成员）；
- 新增页面访问权限码（`page.admin.*`）与角色/权限/组织管理操作码；
- 重写平台三角色与组织四模板的默认权限映射。

`downgrade` 删除新增权限码与 `active_org_id` 列，并把模板还原为 `viewer`。
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0014permissionsystem"
down_revision: Union[str, Sequence[str], None] = "0013unbindplatform"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_PAGE_KEYS: tuple[str, ...] = (
    "users",
    "roles",
    "permissions",
    "organizations",
    "assets",
    "services",
    "skills",
    "bots",
    "model",
    "toolpacks",
    "content",
    "reviews",
    "releases",
    "orphans",
    "drivequota",
    "config",
)

_PAGE_NAMES: dict[str, str] = {
    "users": "User management",
    "roles": "Role management",
    "permissions": "Permission management",
    "organizations": "Organization management",
    "assets": "Asset overview",
    "services": "Service management",
    "skills": "Skill management",
    "bots": "Bot management",
    "model": "Model providers",
    "toolpacks": "Tool packs",
    "content": "Content governance",
    "reviews": "Content review",
    "releases": "Desktop releases",
    "orphans": "Orphan assets",
    "drivequota": "Drive quota",
    "config": "General settings",
}

_NEW_PERMISSIONS: tuple[tuple[str, str, str, str, str, str], ...] = tuple(
    (
        f"page.admin.{key}",
        f"page.admin.{key}",
        "view",
        "page",
        _PAGE_NAMES[key],
        f"Access the {_PAGE_NAMES[key].lower()} page",
    )
    for key in _PAGE_KEYS
) + (
    ("admin.roles.read", "admin.roles", "read", "admin", "View roles", "View roles and their permissions"),
    ("admin.roles.write", "admin.roles", "write", "admin", "Edit roles", "Create, edit and delete roles"),
    ("admin.permissions.read", "admin.permissions", "read", "admin", "View permission catalog", "View the permission catalog"),
    ("admin.permissions.write", "admin.permissions", "write", "admin", "Edit permissions", "Assign permissions to roles"),
    ("admin.organizations.read", "admin.organizations", "read", "admin", "View organizations", "View the platform organization directory"),
    ("admin.organizations.write", "admin.organizations", "write", "admin", "Edit organizations", "Create and edit organizations"),
    ("org.user.read", "org.user", "read", "organization", "View organization users", "View users inside the organization"),
    ("org.user.write", "org.user", "write", "organization", "Edit organization users", "Add, update and remove organization users"),
)

_PLATFORM_ADMIN_CODES: tuple[str, ...] = (
    "admin.users.read",
    "admin.users.write",
    "admin.content.write",
    "admin.settings.read",
    "admin.settings.write",
    "admin.roles.read",
    "admin.permissions.read",
    "admin.organizations.read",
    "asset.bot.read",
    "asset.mcp.read",
    "asset.mcp.write",
    "asset.a2a.read",
    "asset.a2a.write",
    "asset.skill.read",
    "asset.skill.write",
    "page.admin.users",
    "page.admin.roles",
    "page.admin.permissions",
    "page.admin.organizations",
    "page.admin.services",
    "page.admin.skills",
    "page.admin.bots",
    "page.admin.model",
    "page.admin.toolpacks",
    "page.admin.content",
    "page.admin.reviews",
    "page.admin.releases",
    "page.admin.config",
)

_ORG_MANAGER_BASE_CODES: tuple[str, ...] = (
    "org.read",
    "org.member.invite",
    "org.member.remove",
    "org.role.manage",
    "org.user.read",
    "org.user.write",
    "admin.roles.read",
    "admin.roles.write",
    "admin.permissions.read",
    "admin.permissions.write",
    "page.admin.users",
    "page.admin.roles",
    "page.admin.permissions",
    "page.admin.organizations",
)

_ORG_OWNER_CODES: tuple[str, ...] = (
    "org.write",
    "org.plan.manage",
    *_ORG_MANAGER_BASE_CODES,
)

_ORG_ADMIN_CODES: tuple[str, ...] = _ORG_MANAGER_BASE_CODES

_ORG_MEMBER_CODES: tuple[str, ...] = (
    "org.read",
    "asset.bot.read",
    "asset.bot.write",
    "asset.bot.publish",
    "asset.mcp.read",
    "asset.mcp.write",
    "asset.a2a.read",
    "asset.a2a.write",
    "asset.skill.read",
    "asset.skill.write",
    "library.read",
    "library.write",
    "library.share",
    "session.create",
    "session.manage",
)

_ORG_READING_CODES: tuple[str, ...] = (
    "org.read",
    "asset.bot.read",
    "asset.mcp.read",
    "asset.a2a.read",
    "asset.skill.read",
    "library.read",
    "session.create",
)

_PLATFORM_ROLE_DEFAULTS: dict[str, tuple[str, ...]] = {
    "super_admin": (),  # 运行时直通；全量权限码由下方单独处理
    "admin": _PLATFORM_ADMIN_CODES,
    "user": (),
}

_ORG_ROLE_DEFAULTS: dict[str, tuple[str, ...]] = {
    "owner": _ORG_OWNER_CODES,
    "admin": _ORG_ADMIN_CODES,
    "member": _ORG_MEMBER_CODES,
    "reading_member": _ORG_READING_CODES,
}


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "users",
        sa.Column("active_org_id", sa.String(length=36), nullable=True),
    )
    op.create_foreign_key(
        "fk_users_active_org_id",
        "users",
        "organizations",
        ["active_org_id"],
        ["id"],
        ondelete="SET NULL",
    )

    bind = op.get_bind()

    # 组织模板 viewer → reading_member
    bind.execute(
        sa.text(
            "UPDATE roles SET key = 'reading_member', name = 'Reading Member', "
            "description = 'Read-only access for members in training' "
            "WHERE org_id IS NULL AND scope = 'organization' AND key = 'viewer'"
        )
    )

    for code, resource, action, category, name, description in _NEW_PERMISSIONS:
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

    all_codes = bind.execute(sa.text("SELECT code FROM permissions")).scalars().all()
    available = set(all_codes)

    # 系统模板与平台角色共用 org_id IS NULL；按 key + scope 精确定位
    role_rows = bind.execute(sa.text(
        "SELECT id, key, scope FROM roles WHERE org_id IS NULL"
    )).all()

    for role_id, key, scope in role_rows:
        bind.execute(
            sa.text("DELETE FROM role_permissions WHERE role_id = :role_id"),
            {"role_id": role_id},
        )
        if scope == "platform":
            codes = all_codes if key == "super_admin" else _PLATFORM_ROLE_DEFAULTS.get(key, ())
        else:
            codes = _ORG_ROLE_DEFAULTS.get(key, ())
        for code in sorted({item for item in codes if item in available}):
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

    bind.execute(
        sa.text(
            "UPDATE roles SET key = 'viewer', name = 'Viewer', "
            "description = 'Read-only access to organization assets' "
            "WHERE org_id IS NULL AND scope = 'organization' AND key = 'reading_member'"
        )
    )

    for code, *_rest in _NEW_PERMISSIONS:
        bind.execute(
            sa.text("DELETE FROM permissions WHERE code = :code"),
            {"code": code},
        )

    op.drop_constraint("fk_users_active_org_id", "users", type_="foreignkey")
    op.drop_column("users", "active_org_id")
