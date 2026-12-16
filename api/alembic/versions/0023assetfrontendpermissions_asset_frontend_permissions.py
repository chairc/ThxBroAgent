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

"""前台页面接入 asset 类权限码

Revision ID: 0023assetfrontendpermissions
Revises: 0022modelreleasepermissions
Create Date: 2026-12-16 10:00:00.000000

本迁移只改数据，不改表结构：

- 新增前台页面读写权限码：任务（`asset.task.*`、`asset.task.overview.read`）、
  自动化（`asset.automation.*`）、资料库（`asset.library.knowledge.*` /
  `asset.library.drive.*`）；恢复 `asset.bot.write`；
- 平台内置角色 `admin` / `user` 追加 asset 全部读写码（`user` 未加入组织时使用
  平台 asset 权限）；`super_admin` 挂载全部新码；
- 组织模板 `owner` / `admin` / `member` 追加全部 asset 读写码，
  `reading_member` 追加全部 asset 读码；
- 递增全部用户 `authz_version` 使权限快照失效。

`downgrade` 删除本次新增的权限码与角色映射，并移除平台 `user` 角色上的 asset 映射，
恢复迁移前状态。
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0023assetfrontendpermissions"
down_revision: Union[str, Sequence[str], None] = "0022modelreleasepermissions"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_NEW_PERMISSIONS: tuple[tuple[str, str, str, str, str, str], ...] = (
    (
        "asset.task.read",
        "asset.task",
        "read",
        "asset",
        "View tasks",
        "View the task list and session details",
    ),
    (
        "asset.task.write",
        "asset.task",
        "write",
        "asset",
        "Manage tasks",
        "Create tasks and send messages, rename, fork or delete tasks",
    ),
    (
        "asset.task.overview.read",
        "asset.task.overview",
        "read",
        "asset",
        "View task overview",
        "View the read-only task ledger overview",
    ),
    (
        "asset.automation.read",
        "asset.automation",
        "read",
        "asset",
        "View automation",
        "View scheduled tasks, execution history, templates and routines",
    ),
    (
        "asset.automation.write",
        "asset.automation",
        "write",
        "asset",
        "Manage automation",
        "Create, edit, toggle, trigger or delete automation tasks",
    ),
    (
        "asset.library.knowledge.read",
        "asset.library.knowledge",
        "read",
        "asset",
        "View knowledge bases",
        "View knowledge bases, documents and chunks",
    ),
    (
        "asset.library.knowledge.write",
        "asset.library.knowledge",
        "write",
        "asset",
        "Manage knowledge bases",
        "Create, edit or delete knowledge bases, documents and chunks",
    ),
    (
        "asset.library.drive.read",
        "asset.library.drive",
        "read",
        "asset",
        "View drive files",
        "View and download files in the drive",
    ),
    (
        "asset.library.drive.write",
        "asset.library.drive",
        "write",
        "asset",
        "Manage drive files",
        "Upload, edit, delete, share or grant drive files",
    ),
    (
        "asset.bot.write",
        "asset.bot",
        "write",
        "asset",
        "Edit bots",
        "Create bot group chats and manage inbound clients",
    ),
)

# 既有 asset 码（0015 保留）：平台 user 与组织模板需补齐默认映射
_EXISTING_ASSET_CODES: tuple[str, ...] = (
    "asset.bot.read",
    "asset.mcp.read",
    "asset.mcp.write",
    "asset.a2a.read",
    "asset.a2a.write",
    "asset.skill.read",
    "asset.skill.write",
)

_ASSET_READ_CODES: tuple[str, ...] = (
    "asset.task.read",
    "asset.task.overview.read",
    "asset.automation.read",
    "asset.library.knowledge.read",
    "asset.library.drive.read",
    "asset.bot.read",
    "asset.mcp.read",
    "asset.a2a.read",
    "asset.skill.read",
)

_ASSET_WRITE_CODES: tuple[str, ...] = tuple(
    row[0] for row in _NEW_PERMISSIONS if row[2] == "write"
) + (
    "asset.mcp.write",
    "asset.a2a.write",
    "asset.skill.write",
)

_ALL_ASSET_CODES: tuple[str, ...] = tuple(
    dict.fromkeys((*_ASSET_READ_CODES, *_ASSET_WRITE_CODES))
)

_PLATFORM_DEFAULT_ROLES: tuple[str, ...] = ("super_admin", "admin", "user")
_ORG_FULL_ASSET_TEMPLATES: tuple[str, ...] = ("owner", "admin", "member")
_ORG_READ_ONLY_ASSET_TEMPLATES: tuple[str, ...] = ("reading_member",)

_AUTHZ_VERSION_BUMP_SQL = "UPDATE users SET authz_version = authz_version + 1"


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


def _org_template_role_id(bind, key: str):
    """读取组织系统模板角色 ID

    Args:
        bind: 数据库连接
        key: 角色标识
    """
    return bind.execute(
        sa.text(
            "SELECT id FROM roles WHERE org_id IS NULL AND scope = :scope AND key = :key"
        ),
        {"scope": "organization", "key": key},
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


def _delete_role_code(bind, role_id: str, code: str) -> None:
    """删除角色上的指定权限码

    Args:
        bind: 数据库连接
        role_id: 角色 ID
        code: 权限码
    """
    bind.execute(
        sa.text(
            "DELETE FROM role_permissions "
            "WHERE role_id = :role_id AND permission_code = :code"
        ),
        {"role_id": role_id, "code": code},
    )


def upgrade() -> None:
    """Upgrade schema."""
    bind = op.get_bind()

    for row in _NEW_PERMISSIONS:
        _insert_permission(bind, row)

    for key in _PLATFORM_DEFAULT_ROLES:
        role_id = _platform_role_id(bind, key)
        if not role_id:
            continue
        for code in _ALL_ASSET_CODES:
            _add_role_code(bind, role_id, code)

    for key in _ORG_FULL_ASSET_TEMPLATES:
        role_id = _org_template_role_id(bind, key)
        if not role_id:
            continue
        for code in _ALL_ASSET_CODES:
            _add_role_code(bind, role_id, code)

    for key in _ORG_READ_ONLY_ASSET_TEMPLATES:
        role_id = _org_template_role_id(bind, key)
        if not role_id:
            continue
        for code in _ASSET_READ_CODES:
            _add_role_code(bind, role_id, code)

    bind.execute(sa.text(_AUTHZ_VERSION_BUMP_SQL))


def downgrade() -> None:
    """Downgrade schema."""
    bind = op.get_bind()

    new_codes = tuple(row[0] for row in _NEW_PERMISSIONS)
    for code in new_codes:
        bind.execute(
            sa.text("DELETE FROM role_permissions WHERE permission_code = :code"),
            {"code": code},
        )
        bind.execute(
            sa.text("DELETE FROM permissions WHERE code = :code"),
            {"code": code},
        )

    # 平台 user 角色本次追加的既有 asset 码映射需一并移除，恢复迁移前状态
    user_role_id = _platform_role_id(bind, "user")
    if user_role_id:
        for code in _EXISTING_ASSET_CODES:
            _delete_role_code(bind, user_role_id, code)

    bind.execute(sa.text(_AUTHZ_VERSION_BUMP_SQL))
