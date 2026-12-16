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

"""新增系统管理模块动作权限并重命名内容治理写权限

Revision ID: 0021adminmodulepermissions
Revises: 0020permissionsorgread
Create Date: 2026-12-15 17:00:00.000000

- 新增各系统管理模块读 / 写权限码：组织管理、技能管理、Bot 管理、MCP / A2A
  服务管理、服务使用情况、工具包、内容治理、内容审核、资产总览与孤儿资产；
- 将 `admin.content.write` 重命名为 `admin.content.governance.write`，并补
  `admin.content.governance.read`；
- 平台角色按旧码映射补齐新码，避免既有授权因码切换失效；平台内置
  `admin` / `super_admin` 角色补齐默认映射；受影响用户递增 `authz_version`。

`downgrade` 恢复 `admin.content.write` 及旧平台映射，并删除本次新增权限码。
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0021adminmodulepermissions"
down_revision: Union[str, Sequence[str], None] = "0020permissionsorgread"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_NEW_PERMISSIONS: tuple[tuple[str, str, str, str, str, str], ...] = (
    (
        "admin.organizations.read",
        "admin.organizations",
        "read",
        "admin",
        "View organizations",
        "View organizations in organization management",
    ),
    (
        "admin.skill.read",
        "admin.skill",
        "read",
        "admin",
        "View skills",
        "View skills in skill management",
    ),
    (
        "admin.skill.write",
        "admin.skill",
        "write",
        "admin",
        "Edit skills",
        "Edit, publish, enable or disable skills in skill management",
    ),
    (
        "admin.bot.read",
        "admin.bot",
        "read",
        "admin",
        "View bots",
        "View bots in Bot management",
    ),
    (
        "admin.bot.write",
        "admin.bot",
        "write",
        "admin",
        "Edit bots",
        "Create, publish, enable, disable or grant ACL for bots",
    ),
    (
        "admin.mcp.read",
        "admin.mcp",
        "read",
        "admin",
        "View MCP services",
        "View MCP services in service management",
    ),
    (
        "admin.mcp.write",
        "admin.mcp",
        "write",
        "admin",
        "Edit MCP services",
        "Create, edit, delete or toggle MCP services",
    ),
    (
        "admin.a2a.read",
        "admin.a2a",
        "read",
        "admin",
        "View A2A services",
        "View A2A services in service management",
    ),
    (
        "admin.a2a.write",
        "admin.a2a",
        "write",
        "admin",
        "Edit A2A services",
        "Create, edit, delete or toggle A2A services",
    ),
    (
        "admin.server.overview.read",
        "admin.server.overview",
        "read",
        "admin",
        "View service usage",
        "View user service usage in service management",
    ),
    (
        "admin.tools.read",
        "admin.tools",
        "read",
        "admin",
        "View tool packs",
        "View tool packs in capability access",
    ),
    (
        "admin.content.governance.read",
        "admin.content.governance",
        "read",
        "admin",
        "View content governance",
        "View user memories and personal skills for governance",
    ),
    (
        "admin.content.governance.write",
        "admin.content.governance",
        "write",
        "admin",
        "Edit content governance",
        "Archive user memories and personal skills",
    ),
    (
        "admin.content.review.read",
        "admin.content.review",
        "read",
        "admin",
        "View content review",
        "View the content review queue",
    ),
    (
        "admin.content.review.write",
        "admin.content.review",
        "write",
        "admin",
        "Edit content review",
        "Approve or reject content review submissions",
    ),
    (
        "admin.asset.overview.read",
        "admin.asset.overview",
        "read",
        "admin",
        "View asset overview",
        "View platform asset overview",
    ),
    (
        "admin.asset.orphans.read",
        "admin.asset.orphans",
        "read",
        "admin",
        "View orphan assets",
        "View orphan asset report",
    ),
    (
        "admin.asset.orphans.write",
        "admin.asset.orphans",
        "write",
        "admin",
        "Manage orphan assets",
        "Archive orphan skills",
    ),
)

_LEGACY_CONTENT_PERMISSION: tuple[str, str, str, str, str, str] = (
    "admin.content.write",
    "admin.content",
    "write",
    "admin",
    "Moderate content",
    "Archive user memories and skills",
)

# 旧码 → 新码映射（只作用于平台角色，避免把 admin.* 写入组织角色）
_CODE_MAPPINGS: dict[str, tuple[str, ...]] = {
    "admin.content.write": (
        "admin.content.governance.read",
        "admin.content.governance.write",
    ),
    "admin.users.read": (
        "admin.organizations.read",
        "admin.server.overview.read",
    ),
    "asset.skill.read": (
        "admin.skill.read",
        "admin.content.review.read",
    ),
    "asset.skill.write": (
        "admin.skill.write",
        "admin.content.review.write",
    ),
    "asset.bot.read": ("admin.bot.read",),
    "asset.mcp.read": (
        "admin.mcp.read",
        "admin.tools.read",
    ),
    "asset.mcp.write": ("admin.mcp.write",),
    "asset.a2a.read": ("admin.a2a.read",),
    "asset.a2a.write": ("admin.a2a.write",),
}

_PLATFORM_ADMIN_DEFAULT_CODES: tuple[str, ...] = (
    "admin.organizations.read",
    "admin.skill.read",
    "admin.skill.write",
    "admin.bot.read",
    "admin.bot.write",
    "admin.mcp.read",
    "admin.mcp.write",
    "admin.a2a.read",
    "admin.a2a.write",
    "admin.server.overview.read",
    "admin.tools.read",
    "admin.content.governance.read",
    "admin.content.governance.write",
    "admin.content.review.read",
    "admin.content.review.write",
)


def _insert_permission(
        bind,
        row: tuple[str, str, str, str, str, str],
) -> None:
    """幂等插入权限码

    Args:
        bind: 数据库连接
        row: (code, resource, action, category, name, description)
    """
    code, resource, action, category, name, description = row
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


def _platform_role_id(bind, key: str):
    """读取平台内置角色 ID

    Args:
        bind: 数据库连接
        key: 角色标识
    """
    return bind.execute(
        sa.text(
            "SELECT id FROM roles WHERE org_id IS NULL AND scope = :scope AND key = :key"
        ),
        {"scope": "platform", "key": key},
    ).scalar()


def _add_role_code(bind, role_id: str, code: str) -> None:
    """为角色幂等追加权限码

    Args:
        bind: 数据库连接
        role_id: 角色 ID
        code: 权限码
    """
    bind.execute(
        sa.text(
            "INSERT INTO role_permissions (role_id, permission_code) "
            "VALUES (:role_id, :code) ON CONFLICT DO NOTHING"
        ),
        {"role_id": role_id, "code": code},
    )


def _platform_role_ids_with_code(bind, code: str) -> list[str]:
    """查询持有指定码的平台角色 ID

    Args:
        bind: 数据库连接
        code: 权限码
    """
    rows = bind.execute(
        sa.text(
            "SELECT rp.role_id FROM role_permissions rp "
            "JOIN roles r ON r.id = rp.role_id "
            "WHERE r.org_id IS NULL AND r.scope = :scope "
            "AND rp.permission_code = :code"
        ),
        {"scope": "platform", "code": code},
    ).all()
    return [row[0] for row in rows]


def upgrade() -> None:
    """Upgrade schema."""
    bind = op.get_bind()

    for row in _NEW_PERMISSIONS:
        _insert_permission(bind, row)

    for legacy_code, new_codes in _CODE_MAPPINGS.items():
        for role_id in _platform_role_ids_with_code(bind, legacy_code):
            for new_code in new_codes:
                _add_role_code(bind, role_id, new_code)

    admin_role_id = _platform_role_id(bind, "admin")
    if admin_role_id:
        for code in _PLATFORM_ADMIN_DEFAULT_CODES:
            _add_role_code(bind, admin_role_id, code)

    super_admin_role_id = _platform_role_id(bind, "super_admin")
    if super_admin_role_id:
        for row in _NEW_PERMISSIONS:
            _add_role_code(bind, super_admin_role_id, row[0])

    bind.execute(
        sa.text("DELETE FROM role_permissions WHERE permission_code = :code"),
        {"code": "admin.content.write"},
    )
    bind.execute(
        sa.text("DELETE FROM permissions WHERE code = :code"),
        {"code": "admin.content.write"},
    )
    bind.execute(sa.text(
        "UPDATE users SET authz_version = authz_version + 1 "
        "WHERE role IN ('admin', 'super_admin')"
    ))


def downgrade() -> None:
    """Downgrade schema."""
    bind = op.get_bind()

    _insert_permission(bind, _LEGACY_CONTENT_PERMISSION)
    for role_id in _platform_role_ids_with_code(
            bind, "admin.content.governance.write",
    ):
        _add_role_code(bind, role_id, "admin.content.write")

    for row in _NEW_PERMISSIONS:
        code = row[0]
        bind.execute(
            sa.text("DELETE FROM role_permissions WHERE permission_code = :code"),
            {"code": code},
        )
        bind.execute(
            sa.text("DELETE FROM permissions WHERE code = :code"),
            {"code": code},
        )
    bind.execute(sa.text(
        "UPDATE users SET authz_version = authz_version + 1 "
        "WHERE role IN ('admin', 'super_admin')"
    ))
