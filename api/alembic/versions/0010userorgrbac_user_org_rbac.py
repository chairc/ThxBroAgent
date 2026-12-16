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

"""user org rbac: organizations, roles, permissions, plans

Revision ID: 0010userorgrbac
Revises: 0009librarydrive
Create Date: 2026-12-11 12:00:00.000000

用户与组织域：新增组织、组织成员、角色、权限、角色权限、用户角色授予、
订阅计划、计划权益与订阅共 9 张表，并写入内置权限码、系统角色与默认计划。

只新增表与索引，不修改 `users` 表任何列；downgrade 逆序删表即可完整回退
（种子数据随表删除，无残留）。
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, insert as pg_insert

# revision identifiers, used by Alembic.
revision: str = "0010userorgrbac"
down_revision: Union[str, Sequence[str], None] = "0009librarydrive"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# ==================== 内置种子 ====================

# (code, resource, action, category, name, description)
_BUILTIN_PERMISSIONS: tuple[tuple[str, str, str, str, str, str], ...] = (
    ("org.read", "org", "read", "organization", "View organization", "View organization profile and members"),
    ("org.write", "org", "write", "organization", "Edit organization", "Edit organization profile and status"),
    ("org.member.invite", "org", "member.invite", "organization", "Invite members", "Add members to the organization"),
    ("org.member.remove", "org", "member.remove", "organization", "Remove members", "Remove members from the organization"),
    ("org.role.manage", "org", "role.manage", "organization", "Manage roles", "Create and edit organization roles"),
    ("org.plan.manage", "org", "plan.manage", "organization", "Manage plan", "Assign the organization subscription plan"),
    ("asset.bot.read", "asset.bot", "read", "asset", "View bots", "View bots owned by the organization"),
    ("asset.bot.write", "asset.bot", "write", "asset", "Edit bots", "Create and edit bots"),
    ("asset.bot.publish", "asset.bot", "publish", "asset", "Publish bots", "Publish bots to the organization"),
    ("asset.mcp.read", "asset.mcp", "read", "asset", "View MCP services", "View MCP services"),
    ("asset.mcp.write", "asset.mcp", "write", "asset", "Edit MCP services", "Create and edit MCP services"),
    ("asset.a2a.read", "asset.a2a", "read", "asset", "View A2A services", "View A2A services"),
    ("asset.a2a.write", "asset.a2a", "write", "asset", "Edit A2A services", "Create and edit A2A services"),
    ("asset.skill.read", "asset.skill", "read", "asset", "View skills", "View skills"),
    ("asset.skill.write", "asset.skill", "write", "asset", "Edit skills", "Create and edit skills"),
    ("library.read", "library", "read", "library", "View library", "Browse and download library files"),
    ("library.write", "library", "write", "library", "Edit library", "Upload, move and delete library files"),
    ("library.share", "library", "share", "library", "Share library", "Create internal shares and public links"),
    ("session.create", "session", "create", "session", "Start sessions", "Create new task sessions"),
    ("session.manage", "session", "manage", "session", "Manage sessions", "Stop or delete task sessions"),
    ("admin.users.read", "admin.users", "read", "admin", "View users", "View the platform user directory"),
    ("admin.users.write", "admin.users", "write", "admin", "Edit users", "Create, edit and disable users"),
    ("admin.settings.write", "admin.settings", "write", "admin", "Edit settings", "Edit platform settings"),
    ("billing.plan.manage", "billing.plan", "manage", "billing", "Manage plans", "Edit plans and subscriptions"),
)

# 系统角色 -> 权限码（owner 拥有除 admin.* 外的全部权限）
_SYSTEM_ROLES: tuple[tuple[str, str, str], ...] = (
    ("owner", "Owner", "Full control of the organization"),
    ("admin", "Admin", "Manage members, roles and assets"),
    ("member", "Member", "Use and edit organization assets"),
    ("viewer", "Viewer", "Read-only access to organization assets"),
)

# 计划 -> 权益（storage.bytes / sessions.concurrent / bots.max /
# mcp.platform_servers.max / models.tier）
_PLANS: tuple[tuple[str, str, int, str, bool, bool], ...] = (
    ("free", "Free", 0, "Personal use with basic capabilities", True, True),
    ("pro", "Pro", 10, "For individual professionals", False, True),
    ("max", "Max", 20, "For heavy individual workloads", False, True),
    ("ultra", "Ultra", 30, "Highest limits for teams and power users", False, True),
)

_PLAN_ENTITLEMENTS: tuple[tuple[str, str, str, object], ...] = (
    ("free", "storage.bytes", "int", 2147483648),
    ("free", "sessions.concurrent", "int", 1),
    ("free", "bots.max", "int", 3),
    ("free", "mcp.platform_servers.max", "int", 1),
    ("free", "models.tier", "string", "basic"),
    ("pro", "storage.bytes", "int", 21474836480),
    ("pro", "sessions.concurrent", "int", 3),
    ("pro", "bots.max", "int", 10),
    ("pro", "mcp.platform_servers.max", "int", 3),
    ("pro", "models.tier", "string", "standard"),
    ("max", "storage.bytes", "int", 107374182400),
    ("max", "sessions.concurrent", "int", 6),
    ("max", "bots.max", "int", 30),
    ("max", "mcp.platform_servers.max", "int", 10),
    ("max", "models.tier", "string", "advanced"),
    ("ultra", "storage.bytes", "int", 536870912000),
    ("ultra", "sessions.concurrent", "int", 12),
    ("ultra", "bots.max", "int", 100),
    ("ultra", "mcp.platform_servers.max", "int", 50),
    ("ultra", "models.tier", "string", "premium"),
)


def _role_permission_codes() -> dict[str, set[str]]:
    """按系统角色计算权限码集合（owner 排除 admin.*）"""
    all_codes = {row[0] for row in _BUILTIN_PERMISSIONS}
    org_codes = {code for code in all_codes if not code.startswith("admin.")}
    return {
        "owner": org_codes,
        "admin": org_codes - {"org.member.remove", "billing.plan.manage"},
        "member": {
            code for code in org_codes
            if code.endswith(".read") or code.endswith(".write") or code == "session.create"
        } - {"org.write", "org.role.manage", "org.plan.manage", "org.member.invite", "org.member.remove"},
        "viewer": {code for code in org_codes if code.endswith(".read")},
    }


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "organizations",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("slug", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("description", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column("owner_user_id", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=16), server_default=sa.text("'active'"), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP(0)"), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP(0)"), nullable=False),
        sa.ForeignKeyConstraint(["owner_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_organizations_id"),
        sa.UniqueConstraint("slug", name="uq_organizations_slug"),
        comment="组织表",
    )
    op.create_index("ix_organizations_owner_user_id", "organizations", ["owner_user_id"])

    op.create_table(
        "organization_members",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("org_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=16), server_default=sa.text("'active'"), nullable=False),
        sa.Column("invited_by", sa.String(length=255), nullable=True),
        sa.Column("joined_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP(0)"), nullable=False),
        sa.ForeignKeyConstraint(["org_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_organization_members_id"),
        sa.UniqueConstraint("org_id", "user_id", name="uq_organization_members_org_user"),
        comment="组织成员表",
    )
    op.create_index("ix_organization_members_org_id", "organization_members", ["org_id"])
    op.create_index("ix_organization_members_user_id", "organization_members", ["user_id"])

    op.create_table(
        "permissions",
        sa.Column("code", sa.String(length=128), nullable=False),
        sa.Column("resource", sa.String(length=64), nullable=False),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("description", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column("is_builtin", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.PrimaryKeyConstraint("code", name="pk_permissions_code"),
        comment="权限码表",
    )
    op.create_index("ix_permissions_category", "permissions", ["category"])

    op.create_table(
        "roles",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("org_id", sa.String(length=36), nullable=True),
        sa.Column("key", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("description", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column("is_system", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP(0)"), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP(0)"), nullable=False),
        sa.ForeignKeyConstraint(["org_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_roles_id"),
        comment="角色表",
    )
    op.create_index("ix_roles_org_id", "roles", ["org_id"])
    op.create_index(
        "ux_roles_system_key", "roles", ["key"], unique=True,
        postgresql_where=sa.text("org_id IS NULL"),
    )
    op.create_index(
        "ux_roles_org_key", "roles", ["org_id", "key"], unique=True,
        postgresql_where=sa.text("org_id IS NOT NULL"),
    )

    op.create_table(
        "role_permissions",
        sa.Column("role_id", sa.String(length=36), nullable=False),
        sa.Column("permission_code", sa.String(length=128), nullable=False),
        sa.ForeignKeyConstraint(["role_id"], ["roles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["permission_code"], ["permissions.code"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("role_id", "permission_code", name="pk_role_permissions"),
        comment="角色权限映射表",
    )

    op.create_table(
        "user_roles",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=255), nullable=False),
        sa.Column("role_id", sa.String(length=36), nullable=False),
        sa.Column("org_id", sa.String(length=36), nullable=True),
        sa.Column("granted_by", sa.String(length=255), nullable=True),
        sa.Column("granted_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP(0)"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["role_id"], ["roles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["org_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_user_roles_id"),
        comment="用户角色授予表",
    )
    op.create_index("ix_user_roles_user_id", "user_roles", ["user_id"])
    op.create_index("ix_user_roles_role_id", "user_roles", ["role_id"])
    op.create_index("ix_user_roles_org_id", "user_roles", ["org_id"])
    op.create_index(
        "ux_user_roles_platform", "user_roles", ["user_id", "role_id"], unique=True,
        postgresql_where=sa.text("org_id IS NULL"),
    )
    op.create_index(
        "ux_user_roles_org", "user_roles", ["user_id", "role_id", "org_id"], unique=True,
        postgresql_where=sa.text("org_id IS NOT NULL"),
    )

    op.create_table(
        "plans",
        sa.Column("key", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("rank", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("description", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column("is_default", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("is_public", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("status", sa.String(length=16), server_default=sa.text("'active'"), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP(0)"), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP(0)"), nullable=False),
        sa.PrimaryKeyConstraint("key", name="pk_plans_key"),
        comment="订阅计划表",
    )
    op.create_index(
        "ux_plans_default", "plans", ["is_default"], unique=True,
        postgresql_where=sa.text("is_default IS TRUE"),
    )

    op.create_table(
        "plan_entitlements",
        sa.Column("plan_key", sa.String(length=32), nullable=False),
        sa.Column("entitlement_key", sa.String(length=64), nullable=False),
        sa.Column("value_type", sa.String(length=16), nullable=False),
        sa.Column("value_json", JSONB(), nullable=False),
        sa.Column("description", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.ForeignKeyConstraint(["plan_key"], ["plans.key"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("plan_key", "entitlement_key", name="pk_plan_entitlements"),
        comment="计划权益表",
    )

    op.create_table(
        "subscriptions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("subject_type", sa.String(length=16), nullable=False),
        sa.Column("subject_id", sa.String(length=255), nullable=False),
        sa.Column("plan_key", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=16), server_default=sa.text("'active'"), nullable=False),
        sa.Column("started_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP(0)"), nullable=False),
        sa.Column("current_period_end", sa.DateTime(), nullable=True),
        sa.Column("created_by", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP(0)"), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP(0)"), nullable=False),
        sa.ForeignKeyConstraint(["plan_key"], ["plans.key"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_subscriptions_id"),
        comment="订阅表",
    )
    op.create_index("ix_subscriptions_subject_type", "subscriptions", ["subject_type"])
    op.create_index("ix_subscriptions_subject_id", "subscriptions", ["subject_id"])
    op.create_index(
        "ux_subscriptions_active", "subscriptions", ["subject_type", "subject_id"],
        unique=True, postgresql_where=sa.text("status = 'active'"),
    )

    _seed()


def _seed() -> None:
    """写入内置权限码、系统角色与默认计划（幂等）"""
    permissions = sa.table(
        "permissions",
        sa.column("code", sa.String),
        sa.column("resource", sa.String),
        sa.column("action", sa.String),
        sa.column("category", sa.String),
        sa.column("name", sa.String),
        sa.column("description", sa.Text),
        sa.column("is_builtin", sa.Boolean),
    )
    op.execute(
        pg_insert(permissions)
        .values([
            {
                "code": code,
                "resource": resource,
                "action": action,
                "category": category,
                "name": name,
                "description": description,
                "is_builtin": True,
            }
            for code, resource, action, category, name, description in _BUILTIN_PERMISSIONS
        ])
        .on_conflict_do_nothing(index_elements=["code"])
    )

    roles = sa.table(
        "roles",
        sa.column("id", sa.String),
        sa.column("org_id", sa.String),
        sa.column("key", sa.String),
        sa.column("name", sa.String),
        sa.column("description", sa.Text),
        sa.column("is_system", sa.Boolean),
    )
    role_ids = {key: f"role-system-{key}" for key, _name, _desc in _SYSTEM_ROLES}
    # 系统角色已存在时跳过（按 key + org_id IS NULL 判重）
    existing = op.get_bind().execute(
        sa.text("SELECT key FROM roles WHERE org_id IS NULL")
    ).scalars().all()
    existing_keys = set(existing)
    new_roles = [
        {
            "id": role_ids[key],
            "org_id": None,
            "key": key,
            "name": name,
            "description": description,
            "is_system": True,
        }
        for key, name, description in _SYSTEM_ROLES
        if key not in existing_keys
    ]
    if new_roles:
        op.bulk_insert(roles, new_roles)

    role_permissions = sa.table(
        "role_permissions",
        sa.column("role_id", sa.String),
        sa.column("permission_code", sa.String),
    )
    code_map = _role_permission_codes()
    grants = []
    for key in role_ids:
        if key not in existing_keys:
            grants.extend(
                {"role_id": role_ids[key], "permission_code": code}
                for code in sorted(code_map[key])
            )
    if grants:
        op.bulk_insert(role_permissions, grants)

    plans = sa.table(
        "plans",
        sa.column("key", sa.String),
        sa.column("name", sa.String),
        sa.column("rank", sa.Integer),
        sa.column("description", sa.Text),
        sa.column("is_default", sa.Boolean),
        sa.column("is_public", sa.Boolean),
        sa.column("status", sa.String),
    )
    op.execute(
        pg_insert(plans)
        .values([
            {
                "key": key,
                "name": name,
                "rank": rank,
                "description": description,
                "is_default": is_default,
                "is_public": is_public,
                "status": "active",
            }
            for key, name, rank, description, is_default, is_public in _PLANS
        ])
        .on_conflict_do_nothing(index_elements=["key"])
    )

    entitlements = sa.table(
        "plan_entitlements",
        sa.column("plan_key", sa.String),
        sa.column("entitlement_key", sa.String),
        sa.column("value_type", sa.String),
        sa.column("value_json", JSONB),
        sa.column("description", sa.Text),
    )
    op.execute(
        pg_insert(entitlements)
        .values([
            {
                "plan_key": plan_key,
                "entitlement_key": entitlement_key,
                "value_type": value_type,
                "value_json": value,
                "description": "",
            }
            for plan_key, entitlement_key, value_type, value in _PLAN_ENTITLEMENTS
        ])
        .on_conflict_do_nothing(index_elements=["plan_key", "entitlement_key"])
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ux_subscriptions_active", table_name="subscriptions")
    op.drop_index("ix_subscriptions_subject_id", table_name="subscriptions")
    op.drop_index("ix_subscriptions_subject_type", table_name="subscriptions")
    op.drop_table("subscriptions")

    op.drop_table("plan_entitlements")

    op.drop_index("ux_plans_default", table_name="plans")
    op.drop_table("plans")

    op.drop_index("ux_user_roles_org", table_name="user_roles")
    op.drop_index("ux_user_roles_platform", table_name="user_roles")
    op.drop_index("ix_user_roles_org_id", table_name="user_roles")
    op.drop_index("ix_user_roles_role_id", table_name="user_roles")
    op.drop_index("ix_user_roles_user_id", table_name="user_roles")
    op.drop_table("user_roles")

    op.drop_table("role_permissions")

    op.drop_index("ux_roles_org_key", table_name="roles")
    op.drop_index("ux_roles_system_key", table_name="roles")
    op.drop_index("ix_roles_org_id", table_name="roles")
    op.drop_table("roles")

    op.drop_index("ix_permissions_category", table_name="permissions")
    op.drop_table("permissions")

    op.drop_index("ix_organization_members_user_id", table_name="organization_members")
    op.drop_index("ix_organization_members_org_id", table_name="organization_members")
    op.drop_table("organization_members")

    op.drop_index("ix_organizations_owner_user_id", table_name="organizations")
    op.drop_table("organizations")
