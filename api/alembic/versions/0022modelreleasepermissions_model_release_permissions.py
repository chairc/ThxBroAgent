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

"""新增模型供应商与桌面版本管理权限码

Revision ID: 0022modelreleasepermissions
Revises: 0021adminmodulepermissions
Create Date: 2026-12-15 18:00:00.000000

- 新增能力接入-模型供应商读 / 写权限码 `admin.model.read/write` 与
  平台设置-版本管理读 / 写权限码 `admin.releases.read/write`；
- 平台角色按旧 `admin.settings.read/write` 映射补齐新码，避免既有授权因
  权限码拆分失效；平台内置 `admin` 角色补齐默认映射；`super_admin` 挂载
  全部新码；受影响用户递增 `authz_version`。

`downgrade` 删除本次新增权限码及其角色映射，并递增 `authz_version`。
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0022modelreleasepermissions"
down_revision: Union[str, Sequence[str], None] = "0021adminmodulepermissions"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_NEW_PERMISSIONS: tuple[tuple[str, str, str, str, str, str], ...] = (
    (
        "admin.model.read",
        "admin.model",
        "read",
        "admin",
        "View model providers",
        "View model providers and usage in capability access",
    ),
    (
        "admin.model.write",
        "admin.model",
        "write",
        "admin",
        "Manage model providers",
        "Create, edit, enable, disable or delete model providers",
    ),
    (
        "admin.releases.read",
        "admin.releases",
        "read",
        "admin",
        "View desktop releases",
        "View desktop release records in platform settings",
    ),
    (
        "admin.releases.write",
        "admin.releases",
        "write",
        "admin",
        "Manage desktop releases",
        "Publish or delete desktop releases in platform settings",
    ),
)

# 旧 settings 码此前同时承担模型供应商与版本管理委派，按读写拆分补齐新码
_CODE_MAPPINGS: dict[str, tuple[str, ...]] = {
    "admin.settings.read": ("admin.model.read", "admin.releases.read"),
    "admin.settings.write": ("admin.model.write", "admin.releases.write"),
}

_PLATFORM_ADMIN_DEFAULT_CODES: tuple[str, ...] = (
    "admin.model.read",
    "admin.model.write",
    "admin.releases.read",
    "admin.releases.write",
)

_AUTHZ_VERSION_BUMP_SQL = (
    "UPDATE users SET authz_version = authz_version + 1 "
    "WHERE role IN ('admin', 'super_admin') "
    "OR id IN ("
    "SELECT ur.user_id FROM user_roles ur "
    "JOIN roles r ON r.id = ur.role_id "
    "WHERE r.scope = 'platform'"
    ")"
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

    bind.execute(sa.text(_AUTHZ_VERSION_BUMP_SQL))


def downgrade() -> None:
    """Downgrade schema."""
    bind = op.get_bind()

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
    bind.execute(sa.text(_AUTHZ_VERSION_BUMP_SQL))
