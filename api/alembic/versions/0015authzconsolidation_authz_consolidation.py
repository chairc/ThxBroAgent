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

"""Authz consolidation: catalog surfaces, organization console, unconsumed codes

Revision ID: 0015authzconsolidation
Revises: 0014permissionsystem
Create Date: 2026-12-14 10:00:00.000000

本迁移只改数据，不改表结构：
- 新增组织控制台页面码 `page.organization.*`、审计码 `*.audit.read` 与
  `admin.drive.read/write`；
- 删除无任何消费点的动作码（`session.*`、`library.share`、`asset.bot.write/publish`、
  `admin.organizations.read/write`、`admin.permissions.write`）；
- 组织内置角色移除平台管理面权限码（`admin.*` / `page.admin.*`），改为组织页面码；
- 自定义组织角色中的平台管理面权限码一并剥离；
- 平台 `admin` 角色补齐 `admin.drive.read`。

`downgrade` 还原 0014 结束时的权限码集合与角色映射。`library.read/write`
不在本迁移删除范围（`/admin/drive/*` 路由仍在消费），由后续策略切换迁移处理。
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0015authzconsolidation"
down_revision: Union[str, Sequence[str], None] = "0014permissionsystem"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_ORGANIZATION_PAGES: tuple[tuple[str, str], ...] = (
    ("overview", "Organization overview"),
    ("members", "Organization members"),
    ("roles", "Organization roles"),
    ("permissions", "Organization permissions"),
    ("audit", "Organization audit log"),
)

# (code, resource, action, category, name, description)
_NEW_PERMISSIONS: tuple[tuple[str, str, str, str, str, str], ...] = tuple(
    (
        f"page.organization.{key}",
        f"page.organization.{key}",
        "view",
        "page",
        name,
        f"Access the organization {key} page",
    )
    for key, name in _ORGANIZATION_PAGES
) + (
    ("admin.drive.read", "admin.drive", "read", "admin", "View drive quotas", "View drive usage and quotas"),
    ("admin.drive.write", "admin.drive", "write", "admin", "Edit drive quotas", "Edit drive quotas and recompute usage"),
    ("admin.audit.read", "admin.audit", "read", "admin", "View authorization audit", "View platform authorization audit events"),
    ("org.audit.read", "org.audit", "read", "organization", "View organization audit", "View organization authorization audit events"),
)

_RETIRED_CODES: tuple[str, ...] = (
    "session.create",
    "session.manage",
    "library.share",
    "asset.bot.write",
    "asset.bot.publish",
    "admin.organizations.read",
    "admin.organizations.write",
    "admin.permissions.write",
)

# 组织业务能力码（与组织管理面无关，本轮保留）
_ORG_BUSINESS_CODES: tuple[str, ...] = (
    "asset.bot.read",
    "asset.mcp.read",
    "asset.mcp.write",
    "asset.a2a.read",
    "asset.a2a.write",
    "asset.skill.read",
    "asset.skill.write",
)

_ORG_PAGE_CODES: tuple[str, ...] = tuple(
    f"page.organization.{key}" for key, _name in _ORGANIZATION_PAGES
)

_ORG_MANAGER_CODES: tuple[str, ...] = (
    "org.read",
    "org.member.invite",
    "org.member.remove",
    "org.role.manage",
    "org.user.read",
    "org.user.write",
    "org.audit.read",
    *_ORG_PAGE_CODES,
    *_ORG_BUSINESS_CODES,
)

_ORG_ROLE_DEFAULTS: dict[str, tuple[str, ...]] = {
    "owner": ("org.write", "org.plan.manage", *_ORG_MANAGER_CODES),
    "admin": _ORG_MANAGER_CODES,
    "member": ("org.read", *_ORG_BUSINESS_CODES),
    "reading_member": (
        "org.read",
        "asset.bot.read",
        "asset.mcp.read",
        "asset.a2a.read",
        "asset.skill.read",
    ),
}

# 0014 结束时的映射，供 downgrade 还原
_LEGACY_ORG_MANAGER_CODES: tuple[str, ...] = (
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

_LEGACY_ORG_ROLE_DEFAULTS: dict[str, tuple[str, ...]] = {
    "owner": ("org.write", "org.plan.manage", *_LEGACY_ORG_MANAGER_CODES),
    "admin": _LEGACY_ORG_MANAGER_CODES,
    "member": (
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
    ),
    "reading_member": (
        "org.read",
        "asset.bot.read",
        "asset.mcp.read",
        "asset.a2a.read",
        "asset.skill.read",
        "library.read",
        "session.create",
    ),
}

_LEGACY_RETIRED_PERMISSIONS: tuple[tuple[str, str, str, str, str, str], ...] = (
    ("session.create", "session", "create", "session", "Start sessions", "Create new task sessions"),
    ("session.manage", "session", "manage", "session", "Manage sessions", "Stop or delete task sessions"),
    ("library.share", "library", "share", "library", "Share library", "Create internal shares and public links"),
    ("asset.bot.write", "asset.bot", "write", "asset", "Edit bots", "Create and edit bots"),
    ("asset.bot.publish", "asset.bot", "publish", "asset", "Publish bots", "Publish bots to the organization"),
    ("admin.organizations.read", "admin.organizations", "read", "admin", "View organizations", "View the platform organization directory"),
    ("admin.organizations.write", "admin.organizations", "write", "admin", "Edit organizations", "Create and edit organizations"),
    ("admin.permissions.write", "admin.permissions", "write", "admin", "Edit permissions", "Assign permissions to roles"),
)


def _insert_permissions(bind, rows: tuple[tuple[str, str, str, str, str, str], ...]) -> None:
    """插入权限码（幂等）

    Args:
        bind: 数据库连接
        rows: (code, resource, action, category, name, description) 序列
    """
    for code, resource, action, category, name, description in rows:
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


def _rewrite_system_role(bind, key: str, scope: str, codes: tuple[str, ...]) -> None:
    """按给定权限码全量重写系统模板角色映射

    Args:
        bind: 数据库连接
        key: 角色标识
        scope: 角色作用域
        codes: 目标权限码
    """
    role_id = bind.execute(
        sa.text(
            "SELECT id FROM roles WHERE org_id IS NULL AND scope = :scope AND key = :key"
        ),
        {"scope": scope, "key": key},
    ).scalar()
    if not role_id:
        return
    bind.execute(
        sa.text("DELETE FROM role_permissions WHERE role_id = :role_id"),
        {"role_id": role_id},
    )
    for code in sorted(set(codes)):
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

    _insert_permissions(bind, _NEW_PERMISSIONS)

    # 退役码：先删角色映射再删目录项，避免残留悬空授权
    for code in _RETIRED_CODES:
        bind.execute(
            sa.text("DELETE FROM role_permissions WHERE permission_code = :code"),
            {"code": code},
        )
        bind.execute(sa.text("DELETE FROM permissions WHERE code = :code"), {"code": code})

    # 自定义组织角色：剥离平台管理面权限码
    bind.execute(sa.text(
        "DELETE FROM role_permissions WHERE role_id IN ("
        "SELECT id FROM roles WHERE scope = 'organization' AND org_id IS NOT NULL"
        ") AND (permission_code LIKE 'admin.%' OR permission_code LIKE 'page.admin.%')"
    ))

    all_codes = set(bind.execute(sa.text("SELECT code FROM permissions")).scalars().all())
    for key, codes in _ORG_ROLE_DEFAULTS.items():
        _rewrite_system_role(bind, key, "organization", codes)
    _rewrite_system_role(bind, "super_admin", "platform", tuple(all_codes))

    platform_admin_codes = bind.execute(sa.text(
        "SELECT permission_code FROM role_permissions rp "
        "JOIN roles r ON r.id = rp.role_id "
        "WHERE r.org_id IS NULL AND r.scope = 'platform' AND r.key = 'admin'"
    )).scalars().all()
    if "admin.drive.read" in all_codes and "admin.drive.read" not in platform_admin_codes:
        role_id = bind.execute(sa.text(
            "SELECT id FROM roles WHERE org_id IS NULL AND scope = 'platform' AND key = 'admin'"
        )).scalar()
        if role_id:
            bind.execute(
                sa.text(
                    "INSERT INTO role_permissions (role_id, permission_code) "
                    "VALUES (:role_id, :code) ON CONFLICT DO NOTHING"
                ),
                {"role_id": role_id, "code": "admin.drive.read"},
            )


def downgrade() -> None:
    """Downgrade schema."""
    bind = op.get_bind()

    _insert_permissions(bind, _LEGACY_RETIRED_PERMISSIONS)

    for code, *_rest in _NEW_PERMISSIONS:
        bind.execute(
            sa.text("DELETE FROM role_permissions WHERE permission_code = :code"),
            {"code": code},
        )
        bind.execute(sa.text("DELETE FROM permissions WHERE code = :code"), {"code": code})

    all_codes = set(bind.execute(sa.text("SELECT code FROM permissions")).scalars().all())
    for key, codes in _LEGACY_ORG_ROLE_DEFAULTS.items():
        _rewrite_system_role(bind, key, "organization", codes)
    _rewrite_system_role(bind, "super_admin", "platform", tuple(all_codes))

    role_id = bind.execute(sa.text(
        "SELECT id FROM roles WHERE org_id IS NULL AND scope = 'platform' AND key = 'admin'"
    )).scalar()
    if role_id:
        bind.execute(
            sa.text(
                "DELETE FROM role_permissions WHERE role_id = :role_id "
                "AND permission_code = 'admin.drive.read'"
            ),
            {"role_id": role_id},
        )
        # 0014 种子里属于退役码的唯一一条：回退时补回
        bind.execute(
            sa.text(
                "INSERT INTO role_permissions (role_id, permission_code) "
                "VALUES (:role_id, 'admin.organizations.read') ON CONFLICT DO NOTHING"
            ),
            {"role_id": role_id},
        )

